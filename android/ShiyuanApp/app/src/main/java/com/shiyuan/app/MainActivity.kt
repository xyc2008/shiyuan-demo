package com.shiyuan.app

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.media.MediaRecorder
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.shiyuan.app.ui.common.MAX_VOICE_MS
import com.shiyuan.app.ui.common.VOICE_FILENAME
import com.shiyuan.app.ui.common.VOICE_MIME
import com.shiyuan.app.ui.common.announcesWhenItChanges
import com.shiyuan.app.ui.common.asScreenTitle
import com.shiyuan.app.ui.common.asSectionTitle
import com.shiyuan.app.ui.common.shouldRetryAsr
import com.shiyuan.app.ui.common.shouldShowScrollHint
import com.shiyuan.app.ui.common.taskSpeechText
import com.shiyuan.app.ui.common.voiceFallbackPresets
import com.shiyuan.app.ui.theme.FontSize
import com.shiyuan.app.ui.theme.ShiyuanDimens
import com.shiyuan.app.ui.theme.ShiyuanTheme
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.util.Locale

private const val PREFS_NAME = "shiyuan_prefs"
private const val KEY_TOKEN = "access_token"
private const val KEY_BASE_URL = "base_url"
private const val KEY_FONT_SIZE = "font_size"
private const val MAX_PHOTO_BYTES = 5 * 1024 * 1024
private const val MAX_NOTE_CHARS = 300
private const val KEY_VOICE_NOTICE = "voice_notice"
private const val VOICE_CACHE_NAME = "wish_voice.m4a"
private val ISO_DAY = Regex("^(\\d{4})-(\\d{2})-(\\d{2})$")

private enum class Health { CHECKING, CONNECTED, FAILED }

private data class Candidate(
    val taskId: String,
    val code: String,
    val title: String,
    val difficulty: Int,
    val minMinutes: Int,
    val reason: String,
)

private data class TaskCard(
    val planId: String,
    val planItemId: String,
    val position: Int,
    val total: Int,
    val title: String,
    val explanationText: String,
    val actionText: String,
    val criteriaText: String,
    val materials: List<String>,
    val variantNo: Int,
)

private data class Suggestion(
    val adjustmentId: String,
    val message: String,
    val fromTaskTitle: String,
    val fromDifficulty: Int,
    val fromActionText: String,
    val fromExplanationText: String?,
    val toTaskTitle: String?,
    val toDifficulty: Int?,
    val toActionText: String?,
    val variantAfter: Int?,
    val variantExplanationAfter: String?,
)

private data class WorkItem(
    val workId: String,
    val title: String,
    val note: String,
    val imageUrl: String?,
    val completedAt: String,
)

private class PickedPhoto(
    val bytes: ByteArray,
    val mime: String,
    val filename: String,
    val bitmap: ImageBitmap?,
)

private sealed interface Screen {
    data object Home : Screen
    data object Settings : Screen
    data class Input(val draft: String = "") : Screen
    data class Confirm(val text: String) : Screen
    data class Clarify(val question: String, val options: List<Pair<String, String>>) : Screen
    data class Candidates(val fallback: Boolean, val items: List<Candidate>) : Screen
    data class DoTask(val card: TaskCard, val suggestion: Suggestion?) : Screen
    data class Done(val work: WorkItem?) : Screen
    data class Works(val items: List<WorkItem>) : Screen
    data class Failed(val message: String, val back: Screen) : Screen
    data class Transcribe(val text: String) : Screen
    data class VoiceFallback(val message: String) : Screen
}

private fun JSONObject.text(key: String): String = if (isNull(key)) "" else optString(key, "")

private fun JSONObject.textOrNull(key: String): String? =
    if (isNull(key)) null else optString(key, "").ifEmpty { null }

private fun formatDay(day: String): String {
    val match = ISO_DAY.matchEntire(day) ?: return day
    val year = match.groupValues[1]
    val month = match.groupValues[2].trimStart('0').ifEmpty { "0" }
    val date = match.groupValues[3].trimStart('0').ifEmpty { "0" }
    return "${year}年${month}月${date}日"
}

private class ShiyuanSession(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    var screen by mutableStateOf<Screen>(Screen.Home)
        private set
    var busy by mutableStateOf(false)
        private set
    var health by mutableStateOf(Health.CHECKING)
        private set
    var healthIssue by mutableStateOf<String?>(null)
        private set
    var serverUrl by mutableStateOf(BuildConfig.API_BASE)
        private set
    var fontSize by mutableStateOf(FontSize.STANDARD)
        private set
    var asrAvailable by mutableStateOf(false)
        private set
    var voiceNoticeAccepted by mutableStateOf(false)
        private set

    private var token: String? = null
    private var wishId: String? = null
    private var attemptId: String? = null
    private var attemptItemId: String? = null

    init {
        prefs.getString(KEY_BASE_URL, null)?.takeIf { it.isNotBlank() }?.let { saved ->
            serverUrl = saved
            ShiyuanApi.baseUrl = saved
        }
        prefs.getString(KEY_TOKEN, null)?.takeIf { it.isNotBlank() }?.let { saved ->
            token = saved
            ShiyuanApi.token = saved
        }
        prefs.getString(KEY_FONT_SIZE, null)?.let { saved ->
            FontSize.entries.firstOrNull { it.name == saved }?.let { fontSize = it }
        }
        voiceNoticeAccepted = prefs.getBoolean(KEY_VOICE_NOTICE, false)
    }

    fun launch(scope: CoroutineScope, block: suspend () -> Unit) {
        if (busy) return
        busy = true
        scope.launch {
            try {
                block()
            } catch (e: Exception) {
                val message = when (e) {
                    is ApiError -> e.message ?: "出了点问题，请再试一次"
                    is IOException -> "连不上服务，请检查网络或服务器地址"
                    else -> e.message ?: "出了点问题，请再试一次"
                }
                val current = screen
                screen = Screen.Failed(message, if (current is Screen.Failed) current.back else current)
            } finally {
                busy = false
            }
        }
    }

    fun goHome() {
        screen = Screen.Home
    }

    fun backTo(target: Screen) {
        screen = target
    }

    fun openSettings() {
        screen = Screen.Settings
    }

    fun openInput() {
        wishId = null
        attemptId = null
        attemptItemId = null
        screen = Screen.Input()
    }

    fun editWish(text: String) {
        screen = Screen.Input(text)
    }

    fun confirmWish(text: String) {
        screen = Screen.Confirm(text)
    }

    fun useFontSize(value: FontSize) {
        if (value == fontSize) return
        fontSize = value
        prefs.edit().putString(KEY_FONT_SIZE, value.name).apply()
    }

    fun clearLocalData() {
        prefs.edit().clear().apply()
        token = null
        ShiyuanApi.token = null
        ShiyuanApi.baseUrl = null
        wishId = null
        attemptId = null
        attemptItemId = null
        serverUrl = BuildConfig.API_BASE
        fontSize = FontSize.STANDARD
        asrAvailable = false
        voiceNoticeAccepted = false
        health = Health.CHECKING
        healthIssue = null
        screen = Screen.Home
    }

    fun acceptVoiceNotice() {
        voiceNoticeAccepted = true
        prefs.edit().putBoolean(KEY_VOICE_NOTICE, true).apply()
    }

    fun changeServerUrl(raw: String) {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return
        val withScheme =
            if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) trimmed
            else "http://$trimmed"
        val normalized = withScheme.trimEnd('/')
        if (normalized == serverUrl) return
        serverUrl = normalized
        ShiyuanApi.baseUrl = normalized
        token = null
        ShiyuanApi.token = null
        prefs.edit().putString(KEY_BASE_URL, normalized).remove(KEY_TOKEN).apply()
        health = Health.CHECKING
        healthIssue = null
    }

    private suspend fun <T> io(block: suspend () -> T): T = withContext(Dispatchers.IO) { block() }

    private fun saveToken(value: String?) {
        token = value
        ShiyuanApi.token = value
        val editor = prefs.edit()
        if (value == null) editor.remove(KEY_TOKEN) else editor.putString(KEY_TOKEN, value)
        editor.apply()
    }

    private suspend fun ensureToken() {
        if (token != null) return
        val resp = io { ShiyuanApi.post("/api/v1/users/anonymous") }
        saveToken(resp.getString("access_token"))
    }

    private suspend fun <T> authed(block: () -> T): T {
        ensureToken()
        return try {
            block()
        } catch (e: ApiError) {
            if (e.code == "INVALID_TOKEN") {
                saveToken(null)
                ensureToken()
                block()
            } else {
                throw e
            }
        }
    }

    suspend fun checkHealth() {
        health = Health.CHECKING
        healthIssue = null
        try {
            val body = io { ShiyuanApi.get("/healthz") }
            if (body.optString("status") == "ok") {
                health = Health.CONNECTED
                asrAvailable = body.optJSONObject("features")?.optBoolean("asr", false) ?: false
            } else {
                health = Health.FAILED
                asrAvailable = false
                healthIssue = "服务返回不正常"
            }
        } catch (e: IOException) {
            health = Health.FAILED
            asrAvailable = false
            healthIssue = "连不上服务器，请检查网络或地址"
        } catch (e: Exception) {
            health = Health.FAILED
            asrAvailable = false
            healthIssue = e.message ?: "连不上服务器"
        }
    }

    suspend fun submitWish(content: String, inputMode: String = "TEXT", presetId: String? = null) {
        val wish = io {
            authed {
                val body = JSONObject().put("content", content).put("input_mode", inputMode)
                if (presetId != null) body.put("preset_id", presetId)
                ShiyuanApi.post("/api/v1/wishes", body)
            }
        }
        wishId = wish.getString("wish_id")
        val clarification = wish.optJSONObject("clarification")
        if (wish.optString("status") == "NEEDS_CLARIFICATION" && clarification != null) {
            val options = ArrayList<Pair<String, String>>()
            val array = clarification.optJSONArray("options")
            if (array != null) {
                for (i in 0 until array.length()) {
                    val item = array.getJSONObject(i)
                    options.add(item.getString("value") to item.getString("label"))
                }
            }
            screen = Screen.Clarify(clarification.text("question_text"), options)
        } else {
            loadCandidates()
        }
    }

    private suspend fun transcribeOnce(bytes: ByteArray): JSONObject =
        io { authed { ShiyuanApi.transcribe(bytes, VOICE_FILENAME, VOICE_MIME) } }

    suspend fun transcribeVoice(bytes: ByteArray): String {
        val result = try {
            transcribeOnce(bytes)
        } catch (e: ApiError) {
            if (!shouldRetryAsr(e.code)) throw e
            transcribeOnce(bytes)
        } catch (e: IOException) {
            transcribeOnce(bytes)
        }
        val text = result.optString("text").trim()
        if (text.isEmpty()) throw ApiError("ASR_EMPTY_TRANSCRIPT", "没听清，请再说一次")
        return text
    }

    fun launchVoice(scope: CoroutineScope, block: suspend () -> Unit) {
        if (busy) return
        busy = true
        scope.launch {
            try {
                block()
            } catch (e: Exception) {
                val message = when (e) {
                    is ApiError -> e.message ?: "没听清，请再说一次"
                    is IOException -> "连不上服务，请检查网络或服务器地址"
                    else -> e.message ?: "没听清，请再说一次"
                }
                screen = Screen.VoiceFallback(message)
            } finally {
                busy = false
            }
        }
    }

    fun showTranscribe(text: String) {
        screen = Screen.Transcribe(text)
    }

    suspend fun answer(value: String?) {
        val id = wishId ?: return
        val body = if (value == null) JSONObject().put("skipped", true) else JSONObject().put("selected_value", value)
        io { authed { ShiyuanApi.post("/api/v1/wishes/$id/clarifications", body) } }
        loadCandidates()
    }

    private suspend fun loadCandidates() {
        val id = wishId ?: return
        val rec = io { authed { ShiyuanApi.get("/api/v1/wishes/$id/recommendations") } }
        val items = ArrayList<Candidate>()
        val array = rec.optJSONArray("candidates")
        if (array != null) {
            for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                items.add(
                    Candidate(
                        taskId = item.getString("task_id"),
                        code = item.getString("code"),
                        title = item.getString("title"),
                        difficulty = item.optInt("difficulty", 1),
                        minMinutes = item.optInt("min_minutes", 10),
                        reason = item.text("reason"),
                    )
                )
            }
        }
        screen = Screen.Candidates(rec.optBoolean("fallback"), items)
    }

    suspend fun resumeLatest(): Boolean {
        val resp = io { authed { ShiyuanApi.get("/api/v1/plans") } }
        val items = resp.optJSONArray("items") ?: return false
        for (i in 0 until items.length()) {
            val plan = items.getJSONObject(i)
            if (plan.optString("status") == "ACTIVE" && !plan.isNull("current_plan_item_id")) {
                loadCurrent(plan.getString("plan_id"))
                return true
            }
        }
        return false
    }

    suspend fun startPlan(taskId: String) {
        val id = wishId ?: return
        val plan = io {
            authed {
                ShiyuanApi.post("/api/v1/plans", JSONObject().put("wish_id", id).put("start_task_id", taskId))
            }
        }
        loadCurrent(plan.getString("plan_id"))
    }

    private suspend fun loadCurrent(planId: String) {
        val current = io { authed { ShiyuanApi.get("/api/v1/plans/$planId/current-task") } }
        attemptId = null
        attemptItemId = null
        screen = Screen.DoTask(readCard(current, planId, 1), null)
    }

    private fun readCard(current: JSONObject, fallbackPlanId: String, fallbackTotal: Int): TaskCard {
        val task = current.getJSONObject("task")
        val materials = ArrayList<String>()
        val array = task.optJSONArray("materials")
        if (array != null) for (i in 0 until array.length()) materials.add(array.getString(i))
        return TaskCard(
            planId = current.text("plan_id").ifEmpty { fallbackPlanId },
            planItemId = current.getString("plan_item_id"),
            position = current.optInt("position", 1),
            total = current.optInt("total_items", fallbackTotal),
            title = task.getString("title"),
            explanationText = task.text("explanation_text"),
            actionText = task.text("action_text"),
            criteriaText = task.text("criteria_text"),
            materials = materials,
            variantNo = task.optInt("variant_no", 1),
        )
    }

    private suspend fun ensureAttempt(card: TaskCard): String {
        if (attemptId != null && attemptItemId == card.planItemId) return attemptId!!
        val attempt = io {
            authed { ShiyuanApi.post("/api/v1/attempts", JSONObject().put("plan_item_id", card.planItemId)) }
        }
        val fresh = attempt.getString("attempt_id")
        attemptId = fresh
        attemptItemId = card.planItemId
        return fresh
    }

    suspend fun complete(card: TaskCard, rating: String, note: String, photo: PickedPhoto?) {
        val id = ensureAttempt(card)
        try {
            val body = JSONObject().put("self_rating", rating)
            if (note.isNotBlank()) body.put("note", note.trim())
            if (photo != null) {
                val asset = io {
                    authed { ShiyuanApi.upload("/api/v1/assets", photo.bytes, photo.filename, photo.mime) }
                }
                body.put("image_asset_id", asset.getString("asset_id"))
            }
            val result = io { authed { ShiyuanApi.post("/api/v1/attempts/$id/complete", body) } }
            attemptId = null
            attemptItemId = null
            val next = result.optJSONObject("next")
            if (next == null) {
                screen = Screen.Done(result.optJSONObject("work")?.let { readWork(it) })
            } else {
                screen = Screen.DoTask(readCard(next, card.planId, card.total), null)
            }
        } catch (e: ApiError) {
            if (e.code == "ATTEMPT_STALE" || e.code == "ATTEMPT_NOT_ACTIVE") {
                attemptId = null
                attemptItemId = null
                loadCurrent(card.planId)
            } else {
                throw e
            }
        }
    }

    suspend fun askHelp(card: TaskCard) {
        val id = ensureAttempt(card)
        val result = io {
            authed {
                ShiyuanApi.post("/api/v1/attempts/$id/feedback", JSONObject().put("used_help", true))
            }
        }
        val suggestion = result.optJSONObject("suggestion")
        screen = Screen.DoTask(card, suggestion?.let { readSuggestion(it) })
    }

    suspend fun reportTooHard(card: TaskCard) {
        val id = ensureAttempt(card)
        val result = io {
            authed {
                ShiyuanApi.post("/api/v1/attempts/$id/feedback", JSONObject().put("self_rating", "TOO_HARD"))
            }
        }
        val suggestion = result.optJSONObject("suggestion")
        screen = Screen.DoTask(card, suggestion?.let { readSuggestion(it) })
    }

    suspend fun giveUp(card: TaskCard) {
        val id = ensureAttempt(card)
        val result = io { authed { ShiyuanApi.post("/api/v1/attempts/$id/abandon", JSONObject()) } }
        attemptId = null
        attemptItemId = null
        val suggestion = result.optJSONObject("suggestion")
        screen = Screen.DoTask(card, suggestion?.let { readSuggestion(it) })
    }

    suspend fun decide(card: TaskCard, adjustmentId: String, decision: String) {
        io {
            authed {
                ShiyuanApi.post("/api/v1/difficulty-decisions/$adjustmentId", JSONObject().put("decision", decision))
            }
        }
        loadCurrent(card.planId)
    }

    suspend fun nextExample(card: TaskCard, onNoMore: () -> Unit) {
        val result = io {
            authed {
                ShiyuanApi.post("/api/v1/plans/${card.planId}/current-task/next-variant", JSONObject())
            }
        }
        val current = result.optJSONObject("current_task")
        if (result.optBoolean("changed") && current != null) {
            screen = Screen.DoTask(readCard(current, card.planId, card.total), null)
        } else {
            onNoMore()
        }
    }

    suspend fun refreshWorks() {
        val works = io { authed { ShiyuanApi.get("/api/v1/works") } }
        val items = ArrayList<WorkItem>()
        val array = works.optJSONArray("items")
        if (array != null) {
            for (i in 0 until array.length()) items.add(readWork(array.getJSONObject(i)))
        }
        screen = Screen.Works(items)
    }

    suspend fun updateWork(workId: String, note: String, photo: PickedPhoto?) {
        if (workId.isBlank()) return
        val trimmed = note.trim()
        val body = JSONObject()
        body.put("note", if (trimmed.isEmpty()) JSONObject.NULL else trimmed)
        if (photo != null) {
            val asset = io {
                authed { ShiyuanApi.upload("/api/v1/assets", photo.bytes, photo.filename, photo.mime) }
            }
            body.put("image_asset_id", asset.getString("asset_id"))
        }
        val updated = io { authed { ShiyuanApi.patch("/api/v1/works/$workId", body) } }
        val item = readWork(updated)
        when (val current = screen) {
            is Screen.Works -> screen = Screen.Works(current.items.map { if (it.workId == item.workId) item else it })
            is Screen.Done -> screen = Screen.Done(item)
            else -> Unit
        }
    }

    private fun readWork(json: JSONObject) = WorkItem(
        workId = json.text("work_id"),
        title = json.text("title"),
        note = json.text("note"),
        imageUrl = json.textOrNull("image_url"),
        completedAt = json.text("completed_at").take(10),
    )

    private fun readSuggestion(json: JSONObject) = Suggestion(
        adjustmentId = json.text("adjustment_id"),
        message = json.text("message"),
        fromTaskTitle = json.text("from_task_title"),
        fromDifficulty = json.optInt("from_difficulty", 0),
        fromActionText = json.text("from_action_text"),
        fromExplanationText = json.textOrNull("from_explanation_text"),
        toTaskTitle = json.textOrNull("to_task_title"),
        toDifficulty = if (json.isNull("to_difficulty")) null else json.optInt("to_difficulty"),
        toActionText = json.textOrNull("to_action_text"),
        variantAfter = if (json.isNull("variant_after")) null else json.optInt("variant_after"),
        variantExplanationAfter = json.textOrNull("variant_explanation_after"),
    )
}

// 用系统自带的朗读引擎把任务卡念出来：不联网、不花钱；手机没装中文语音包时提示一句。
private class Speaker(context: Context) {
    private val appContext = context.applicationContext
    private var engine: TextToSpeech? = null
    private var initialized = false
    private var initOk = false
    private var languageChecked = false
    private var languageOk = false
    private var failed = false
    private var pending: String? = null

    init {
        engine = TextToSpeech(appContext) { status -> onInit(status) }
    }

    private fun onInit(status: Int) {
        initialized = true
        initOk = status == TextToSpeech.SUCCESS
        if (!initOk) {
            failed = true
            pending = null
            return
        }
        pending?.let { text ->
            pending = null
            speak(text)
        }
    }

    fun speak(text: String) {
        if (text.isBlank()) return
        if (failed) {
            Toast.makeText(appContext, "这台手机暂时不能朗读", Toast.LENGTH_SHORT).show()
            return
        }
        if (!initialized) {
            pending = text
            return
        }
        val tts = engine
        if (!initOk || tts == null) {
            failed = true
            Toast.makeText(appContext, "这台手机暂时不能朗读", Toast.LENGTH_SHORT).show()
            return
        }
        if (!languageChecked) {
            languageChecked = true
            val result = tts.setLanguage(Locale.SIMPLIFIED_CHINESE)
            languageOk = result != TextToSpeech.LANG_MISSING_DATA &&
                result != TextToSpeech.LANG_NOT_SUPPORTED && result >= 0
        }
        if (!languageOk) {
            failed = true
            Toast.makeText(appContext, "这台手机暂时不能朗读", Toast.LENGTH_SHORT).show()
            return
        }
        tts.stop()
        tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "shiyuan-task")
    }

    fun release() {
        pending = null
        engine?.stop()
        engine?.shutdown()
        engine = null
    }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            ShiyuanRoot()
        }
    }
}

@Composable
private fun ShiyuanRoot() {
    val context = LocalContext.current
    val session = remember { ShiyuanSession(context.applicationContext) }
    ShiyuanTheme(fontSize = session.fontSize) {
        Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
            val scope = rememberCoroutineScope()
            LaunchedEffect(Unit) {
                session.launch(scope) { session.checkHealth() }
            }
            val scroll = rememberScrollState()
            val showScrollHint by remember {
                derivedStateOf {
                    shouldShowScrollHint(scroll.viewportSize, scroll.value, scroll.canScrollForward)
                }
            }
            Box(modifier = Modifier.fillMaxSize()) {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .verticalScroll(scroll)
                        .padding(horizontal = ShiyuanDimens.screenPadding, vertical = ShiyuanDimens.gapLg),
                    verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapMd),
                ) {
                    when (val state = session.screen) {
                        is Screen.Home -> HomeScreen(session, scope)
                        is Screen.Settings -> SettingsScreen(session, scope)
                        is Screen.Input -> InputScreen(state, session, scope)
                        is Screen.Confirm -> ConfirmScreen(state, session, scope)
                        is Screen.Clarify -> ClarifyScreen(state, session, scope)
                        is Screen.Candidates -> CandidatesScreen(state, session, scope)
                        is Screen.DoTask -> DoTaskScreen(state, session, scope)
                        is Screen.Done -> DoneScreen(state, session, scope)
                        is Screen.Works -> WorksScreen(state, session, scope)
                        is Screen.Failed -> FailedScreen(state, session)
                        is Screen.Transcribe -> TranscribeScreen(state, session, scope)
                        is Screen.VoiceFallback -> VoiceFallbackScreen(state, session, scope)
                    }
                    if (session.busy) {
                        CircularProgressIndicator(modifier = Modifier.padding(top = ShiyuanDimens.gapSm))
                    }
                    Spacer(modifier = Modifier.height(ShiyuanDimens.gapLg))
                }
                if (showScrollHint) {
                    ScrollMoreHint(
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .padding(bottom = ShiyuanDimens.gapMd),
                    )
                }
            }
        }
    }
}

// 不拦截触摸的浮标：只是提示，点在它下面的按钮照样能点上。
@Composable
private fun ScrollMoreHint(modifier: Modifier = Modifier) {
    Text(
        text = "下面还有，往下滑",
        modifier = modifier
            .clip(MaterialTheme.shapes.large)
            .background(MaterialTheme.colorScheme.secondaryContainer)
            .padding(horizontal = ShiyuanDimens.gapMd, vertical = ShiyuanDimens.gapSm),
        style = MaterialTheme.typography.labelMedium,
        color = MaterialTheme.colorScheme.onSecondaryContainer,
    )
}

@Composable
private fun ScreenTitle(text: String, state: String? = null) {
    Text(
        text = text,
        modifier = Modifier.asScreenTitle(state),
        style = MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Medium),
    )
}

@Composable
private fun SectionTitle(text: String) {
    Text(
        text = text,
        modifier = Modifier.asSectionTitle(),
        style = MaterialTheme.typography.titleSmall.copy(fontWeight = FontWeight.Medium),
    )
}

@Composable
private fun ShiyuanCard(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Card(
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
    ) {
        content()
    }
}

@Composable
private fun HomeScreen(session: ShiyuanSession, scope: CoroutineScope) {
    val context = LocalContext.current
    Text(
        text = "拾愿",
        modifier = Modifier.asScreenTitle(),
        style = MaterialTheme.typography.displaySmall,
    )
    Text("您好，今天想做点什么？", style = MaterialTheme.typography.titleLarge)
    ShiyuanCard {
        Column(
            modifier = Modifier.padding(ShiyuanDimens.cardPadding),
            verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapMd),
        ) {
            when (session.health) {
                Health.CHECKING -> Text(
                    "正在连接服务…",
                    modifier = Modifier.announcesWhenItChanges(),
                    style = MaterialTheme.typography.bodyMedium,
                )
                Health.CONNECTED -> Text(
                    "服务已连接",
                    modifier = Modifier.announcesWhenItChanges(),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.primary,
                )
                Health.FAILED -> Text(
                    "服务未连接：${session.healthIssue ?: "请检查网络"}",
                    modifier = Modifier.announcesWhenItChanges(),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.error,
                )
            }
            Text(
                "服务器地址：${session.serverUrl}",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (session.health != Health.CONNECTED) {
                QuietButton("再试一次", enabled = !session.busy) {
                    session.launch(scope) { session.checkHealth() }
                }
            }
        }
    }
    BigButton("记录我的愿望", enabled = !session.busy) { session.openInput() }
    QuietButton("继续上次没做完的", enabled = !session.busy) {
        session.launch(scope) {
            val resumed = session.resumeLatest()
            if (!resumed) {
                Toast.makeText(context, "还没有没做完的任务，先记录一个愿望吧", Toast.LENGTH_SHORT).show()
            }
        }
    }
    QuietButton("我的作品", enabled = !session.busy) {
        session.launch(scope) { session.refreshWorks() }
    }
    QuietButton("设置", enabled = !session.busy) { session.openSettings() }
}

@Composable
private fun SettingsScreen(session: ShiyuanSession, scope: CoroutineScope) {
    var editingUrl by remember { mutableStateOf(false) }
    var confirmingReset by remember { mutableStateOf(false) }
    ScreenTitle("设置")

    SectionTitle("字号")
    Text(
        "觉得字小，可以调大一号，选完马上生效。",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    FontSize.entries.forEach { option ->
        val current = session.fontSize == option
        QuietButton(
            label = if (current) "${option.label}（正在用）" else option.label,
            enabled = !session.busy,
        ) {
            session.useFontSize(option)
        }
    }

    SectionTitle("服务器")
    Text(
        session.serverUrl,
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    QuietButton("改服务器地址", enabled = !session.busy) { editingUrl = true }

    SectionTitle("本机数据")
    QuietButton("清空本机数据，重新来一遍", enabled = !session.busy) { confirmingReset = true }

    SectionTitle("关于")
    Text(
        "拾愿 ${BuildConfig.VERSION_NAME}（演示版）",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }

    if (editingUrl) {
        ServerUrlDialog(session, scope) { editingUrl = false }
    }
    if (confirmingReset) {
        AlertDialog(
            onDismissRequest = { confirmingReset = false },
            title = {
                Text(
                    "清空本机数据？",
                    style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Medium),
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapMd)) {
                    Text(
                        "会清掉这台手机上的登录、服务器地址和字号设置，回到刚装好的样子。服务器里已经记下的作品不会被删。",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    BigButton("清空本机数据", enabled = !session.busy) {
                        confirmingReset = false
                        session.clearLocalData()
                        session.launch(scope) { session.checkHealth() }
                    }
                    QuietButton("先不清") { confirmingReset = false }
                }
            },
            confirmButton = {},
        )
    }
}

@Composable
private fun ServerUrlDialog(session: ShiyuanSession, scope: CoroutineScope, onClose: () -> Unit) {
    var input by remember { mutableStateOf(session.serverUrl) }
    AlertDialog(
        onDismissRequest = onClose,
        title = {
            Text(
                "服务器地址",
                style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Medium),
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapMd)) {
                Text(
                    "手机和电脑连同一个 Wi-Fi 时，填电脑的地址，比如 http://192.168.1.20:8011",
                    style = MaterialTheme.typography.bodyMedium,
                )
                OutlinedTextField(
                    value = input,
                    onValueChange = { input = it },
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = ShiyuanDimens.buttonHeight),
                    singleLine = true,
                    textStyle = MaterialTheme.typography.bodyLarge,
                )
                BigButton("保存", enabled = input.isNotBlank() && !session.busy) {
                    session.changeServerUrl(input)
                    onClose()
                    session.launch(scope) { session.checkHealth() }
                }
                QuietButton("不改了") { onClose() }
            }
        },
        confirmButton = {},
    )
}

@Composable
private fun InputScreen(state: Screen.Input, session: ShiyuanSession, scope: CoroutineScope) {
    var content by remember(state.draft) { mutableStateOf(state.draft) }
    var recording by remember { mutableStateOf(false) }
    var recorder by remember { mutableStateOf<MediaRecorder?>(null) }
    var voiceFile by remember { mutableStateOf<File?>(null) }
    var showVoiceNotice by remember { mutableStateOf(false) }
    val context = LocalContext.current

    fun cleanupRecorder() {
        val current = recorder
        recorder = null
        recording = false
        if (current != null) {
            runCatching { current.stop() }
            runCatching { current.reset() }
            runCatching { current.release() }
        }
        voiceFile?.let { file -> runCatching { file.delete() } }
        voiceFile = null
    }

    fun stopAndUpload() {
        val current = recorder ?: return
        recorder = null
        recording = false
        val file = voiceFile
        voiceFile = null
        val stopped = runCatching { current.stop() }
        runCatching { current.reset() }
        runCatching { current.release() }
        if (stopped.isFailure || file == null) {
            file?.let { leftover -> runCatching { leftover.delete() } }
            Toast.makeText(context, "没录上，再说一次", Toast.LENGTH_SHORT).show()
            return
        }
        session.launchVoice(scope) {
            val bytes = try {
                withContext(Dispatchers.IO) { file.readBytes() }
            } catch (e: IOException) {
                withContext(Dispatchers.IO) { runCatching { file.delete() } }
                throw ApiError("VOICE_FILE_MISSING", "没录上，再说一次")
            }
            try {
                session.showTranscribe(session.transcribeVoice(bytes))
            } finally {
                withContext(Dispatchers.IO) { runCatching { file.delete() } }
            }
        }
    }

    @Suppress("DEPRECATION")
    fun createRecorder(): MediaRecorder =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) MediaRecorder(context) else MediaRecorder()

    fun startRecording() {
        if (recording || session.busy) return
        val file = File(context.cacheDir, VOICE_CACHE_NAME)
        runCatching { if (file.exists()) file.delete() }
        val fresh = createRecorder()
        try {
            fresh.setAudioSource(MediaRecorder.AudioSource.MIC)
            fresh.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            fresh.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            fresh.setMaxDuration(MAX_VOICE_MS)
            fresh.setOutputFile(file.absolutePath)
            fresh.setOnInfoListener { _, what, _ ->
                if (what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED) stopAndUpload()
            }
            fresh.prepare()
            fresh.start()
        } catch (e: Exception) {
            runCatching { fresh.reset() }
            runCatching { fresh.release() }
            runCatching { file.delete() }
            Toast.makeText(context, "麦克风用不了，先打字吧", Toast.LENGTH_SHORT).show()
            return
        }
        recorder = fresh
        voiceFile = file
        recording = true
    }

    fun hasMicPermission(): Boolean =
        context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) {
            startRecording()
        } else {
            Toast.makeText(context, "没有麦克风权限，先打字吧", Toast.LENGTH_SHORT).show()
        }
    }

    fun startVoiceNow() {
        if (hasMicPermission()) {
            startRecording()
        } else {
            permissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    fun beginVoice() {
        if (session.busy || recording) return
        if (!session.voiceNoticeAccepted) {
            showVoiceNotice = true
        } else {
            startVoiceNow()
        }
    }

    DisposableEffect(Unit) {
        onDispose { cleanupRecorder() }
    }

    ScreenTitle("记录我的愿望")
    Text("您想做成一件什么事？说给我听听，或者打出来。", style = MaterialTheme.typography.bodyLarge)
    when {
        session.asrAvailable && recording -> {
            Text(
                "正在听您说，最多 60 秒。",
                modifier = Modifier.announcesWhenItChanges(),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            BigButton("说完了，转成字", enabled = !session.busy) { stopAndUpload() }
            QuietButton("不说了，取消", enabled = !session.busy) { cleanupRecorder() }
        }
        session.asrAvailable -> {
            BigButton("点一下，开始说话", enabled = !session.busy) { beginVoice() }
            Text(
                "也可以直接在下面打字。",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        else -> Text(
            "语音输入还没开通，先打字吧。",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
    OutlinedTextField(
        value = content,
        onValueChange = { content = it },
        modifier = Modifier.fillMaxWidth(),
        enabled = !recording,
        minLines = 3,
        textStyle = MaterialTheme.typography.bodyLarge,
    )
    if (session.asrAvailable) {
        QuietButton(
            "下一步，确认一下",
            enabled = content.isNotBlank() && !session.busy && !recording,
        ) {
            session.confirmWish(content.trim())
        }
    } else {
        BigButton("下一步，确认一下", enabled = content.isNotBlank() && !session.busy) {
            session.confirmWish(content.trim())
        }
    }
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }
    Text(
        "比如：我想在阳台上种点花，让我妈高兴高兴",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )

    if (showVoiceNotice) {
        AlertDialog(
            onDismissRequest = { showVoiceNotice = false },
            title = {
                Text(
                    "先用语音说一句？",
                    style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Medium),
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapMd)) {
                    Text(
                        "您说的话只用来转成文字，转完就不会留在服务器上。同意后我们才上传录音。",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    BigButton("知道啦，开始说", enabled = !session.busy) {
                        showVoiceNotice = false
                        session.acceptVoiceNotice()
                        startVoiceNow()
                    }
                    QuietButton("先打字") { showVoiceNotice = false }
                }
            },
            confirmButton = {},
        )
    }
}

@Composable
private fun TranscribeScreen(state: Screen.Transcribe, session: ShiyuanSession, scope: CoroutineScope) {
    var text by remember(state.text) { mutableStateOf(state.text) }
    ScreenTitle("我听到的是这句")
    Text("您看是不是您想说的？不对就点一下改一改。", style = MaterialTheme.typography.bodyLarge)
    OutlinedTextField(
        value = text,
        onValueChange = { text = it },
        modifier = Modifier.fillMaxWidth(),
        minLines = 3,
        textStyle = MaterialTheme.typography.bodyLarge,
    )
    BigButton("就是这样", enabled = text.isNotBlank() && !session.busy) {
        session.launch(scope) { session.submitWish(text.trim(), inputMode = "VOICE") }
    }
    QuietButton("再说一次", enabled = !session.busy) { session.openInput() }
    QuietButton("回去打字改", enabled = !session.busy) { session.editWish(text) }
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }
}

@Composable
private fun VoiceFallbackScreen(state: Screen.VoiceFallback, session: ShiyuanSession, scope: CoroutineScope) {
    ScreenTitle("我还没听清")
    Text(state.message.ifBlank { "没听清，请再说一次" }, style = MaterialTheme.typography.bodyLarge)
    Text(
        "咱们换个办法：先点一句最像您心意的常见心愿，或者回去自己打字。",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    voiceFallbackPresets().forEach { (content, presetId) ->
        BigButton(content, enabled = !session.busy) {
            session.launch(scope) { session.submitWish(content, inputMode = "PRESET", presetId = presetId) }
        }
    }
    QuietButton("还是打字吧", enabled = !session.busy) { session.openInput() }
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }
}

@Composable
private fun ConfirmScreen(state: Screen.Confirm, session: ShiyuanSession, scope: CoroutineScope) {
    var text by remember(state.text) { mutableStateOf(state.text) }
    ScreenTitle("我听到的是这句")
    Text("您看看对不对，不对就点一下改一改。", style = MaterialTheme.typography.bodyLarge)
    OutlinedTextField(
        value = text,
        onValueChange = { text = it },
        modifier = Modifier.fillMaxWidth(),
        minLines = 3,
        textStyle = MaterialTheme.typography.bodyLarge,
    )
    BigButton("就这一句，确认", enabled = text.isNotBlank() && !session.busy) {
        session.launch(scope) { session.submitWish(text.trim()) }
    }
    QuietButton("回去改一改", enabled = !session.busy) { session.editWish(text) }
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }
}

@Composable
private fun ClarifyScreen(state: Screen.Clarify, session: ShiyuanSession, scope: CoroutineScope) {
    Text(
        "还差一句话",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    ScreenTitle(state.question)
    state.options.forEach { (value, label) ->
        BigButton(label, enabled = !session.busy) {
            session.launch(scope) { session.answer(value) }
        }
    }
    QuietButton("说不清，先跳过", enabled = !session.busy) {
        session.launch(scope) { session.answer(null) }
    }
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }
}

@Composable
private fun CandidatesScreen(state: Screen.Candidates, session: ShiyuanSession, scope: CoroutineScope) {
    ScreenTitle("我想到这几件事，您挑一件")
    if (state.fallback) {
        Text(
            "这个我还在学，先给您几件通用的入门小事。",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
    state.items.forEach { candidate ->
        ShiyuanCard {
            Column(
                modifier = Modifier.padding(ShiyuanDimens.cardPadding),
                verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapSm),
            ) {
                Text(
                    "${candidate.code}　${candidate.title}",
                    style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Medium),
                )
                Text(
                    "难度 ${candidate.difficulty} 级 · 大约 ${candidate.minMinutes} 分钟",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                if (candidate.reason.isNotBlank()) {
                    Text(candidate.reason, style = MaterialTheme.typography.bodyMedium)
                }
                Spacer(modifier = Modifier.height(ShiyuanDimens.gapSm))
                BigButton("就做这一件", enabled = !session.busy) {
                    session.launch(scope) { session.startPlan(candidate.taskId) }
                }
            }
        }
    }
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }
}

@Composable
private fun DoTaskScreen(state: Screen.DoTask, session: ShiyuanSession, scope: CoroutineScope) {
    val card = state.card
    var note by remember(card.planItemId, card.variantNo) { mutableStateOf("") }
    var picked by remember(card.planItemId, card.variantNo) { mutableStateOf<PickedPhoto?>(null) }
    val context = LocalContext.current
    val speaker = remember { Speaker(context.applicationContext) }
    DisposableEffect(speaker) {
        onDispose { speaker.release() }
    }
    var speechPlayed by remember(card.planItemId, card.variantNo) { mutableStateOf(false) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            scope.launch {
                val photo = withContext(Dispatchers.IO) { loadPickedPhoto(context, uri) }
                if (photo != null) {
                    picked = photo
                } else {
                    Toast.makeText(
                        context,
                        "这张照片读不出来或太大了，请换一张 5MB 以内的照片",
                        Toast.LENGTH_SHORT,
                    ).show()
                }
            }
        }
    }

    Text(
        "第 ${card.position} 件，共 ${card.total} 件",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    ScreenTitle(card.title, state = "第 ${card.position} 件，共 ${card.total} 件")
    if (card.variantNo > 1) {
        Text(
            "这一次换了一种讲法",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
    if (card.explanationText.isNotBlank()) {
        Text(card.explanationText, style = MaterialTheme.typography.bodyLarge)
    }

    if (card.actionText.isNotBlank()) {
        SectionTitle("怎么做")
        Text(card.actionText, style = MaterialTheme.typography.bodyLarge)
    }
    if (card.criteriaText.isNotBlank()) {
        SectionTitle("做完的样子")
        Text(card.criteriaText, style = MaterialTheme.typography.bodyLarge)
    }
    if (card.materials.isNotEmpty()) {
        Text(
            "手边要有：" + card.materials.joinToString("、"),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
    QuietButton(
        label = if (speechPlayed) "再听一遍" else "听一遍",
        enabled = !session.busy,
    ) {
        speaker.speak(
            taskSpeechText(
                card.title,
                card.explanationText,
                card.actionText,
                card.criteriaText,
                card.materials,
            )
        )
        speechPlayed = true
    }

    OutlinedTextField(
        value = note,
        onValueChange = { if (it.length <= MAX_NOTE_CHARS) note = it },
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = ShiyuanDimens.buttonHeight),
        label = { Text("想记一句就写在这里") },
        textStyle = MaterialTheme.typography.bodyLarge,
    )
    picked?.bitmap?.let { bitmap ->
        Image(
            bitmap = bitmap,
            contentDescription = "选好的照片",
            modifier = Modifier
                .fillMaxWidth()
                .height(180.dp),
            contentScale = ContentScale.Crop,
        )
    }
    QuietButton(
        label = if (picked == null) "拍一张或选一张照片（可以不传）" else "换一张照片",
        enabled = !session.busy,
    ) {
        picker.launch("image/*")
    }
    BigButton("我做好了", enabled = !session.busy) {
        session.launch(scope) { session.complete(card, "JUST_RIGHT", note, picked) }
    }
    QuietButton("帮我一下", enabled = !session.busy) {
        session.launch(scope) { session.askHelp(card) }
    }
    QuietButton("有点难", enabled = !session.busy) {
        session.launch(scope) { session.reportTooHard(card) }
    }
    QuietButton("换个例子", enabled = !session.busy) {
        session.launch(scope) {
            session.nextExample(card) {
                Toast.makeText(context, "暂时只有这一种讲法", Toast.LENGTH_SHORT).show()
            }
        }
    }
    QuietButton("先不做了", enabled = !session.busy) {
        session.launch(scope) { session.giveUp(card) }
    }
    state.suggestion?.let { suggestion ->
        SuggestionDialog(suggestion, card, session, scope)
    }
}

@Composable
private fun SuggestionDialog(
    suggestion: Suggestion,
    card: TaskCard,
    session: ShiyuanSession,
    scope: CoroutineScope,
) {
    val toTitle = suggestion.toTaskTitle
    val hasVariant = suggestion.variantAfter != null
    val title = when {
        toTitle != null -> "要不要换个更容易的？"
        hasVariant -> "要不要换一种讲法？"
        else -> "先歇一歇，好吗？"
    }
    AlertDialog(
        onDismissRequest = {
            session.launch(scope) { session.decide(card, suggestion.adjustmentId, "DISMISS") }
        },
        title = {
            Text(
                title,
                style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Medium),
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapMd)) {
                Text(suggestion.message, style = MaterialTheme.typography.bodyLarge)
                if (toTitle != null) {
                    SectionTitle("现在这一步")
                    Text(
                        suggestion.fromActionText.ifBlank { suggestion.fromTaskTitle },
                        style = MaterialTheme.typography.bodyLarge,
                    )
                    SectionTitle("改小后这一步")
                    Text(
                        suggestion.toActionText ?: toTitle,
                        style = MaterialTheme.typography.bodyLarge,
                    )
                    Text(
                        "原来：${suggestion.fromTaskTitle}（难度 ${suggestion.fromDifficulty} 级）",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Text(
                        "换成：$toTitle（难度 ${suggestion.toDifficulty ?: suggestion.fromDifficulty} 级）",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                } else if (hasVariant) {
                    SectionTitle("现在这一步")
                    Text(
                        suggestion.fromExplanationText ?: suggestion.fromTaskTitle,
                        style = MaterialTheme.typography.bodyLarge,
                    )
                    suggestion.variantExplanationAfter?.takeIf { it.isNotBlank() }?.let { after ->
                        SectionTitle("改小后这一步")
                        Text(after, style = MaterialTheme.typography.bodyLarge)
                    }
                    Text(
                        "还是做「${suggestion.fromTaskTitle}」，只换一种更容易听懂的讲法。",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                if (toTitle != null || hasVariant) {
                    Text(
                        "您同意才会换，不同意就还按原来的做。",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    BigButton(
                        label = if (toTitle != null) "同意，降一级" else "同意，换讲法",
                        enabled = !session.busy,
                    ) {
                        session.launch(scope) { session.decide(card, suggestion.adjustmentId, "ACCEPT") }
                    }
                }
                QuietButton(
                    label = "先不降",
                    enabled = !session.busy,
                ) {
                    session.launch(scope) { session.decide(card, suggestion.adjustmentId, "DECLINE") }
                }
            }
        },
        confirmButton = {},
    )
}

@Composable
private fun DoneScreen(state: Screen.Done, session: ShiyuanSession, scope: CoroutineScope) {
    var editing by remember { mutableStateOf(false) }
    ScreenTitle("这一轮做完了")
    state.work?.let { work ->
        ShiyuanCard {
            Column(
                modifier = Modifier.padding(ShiyuanDimens.cardPadding),
                verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapSm),
            ) {
                SectionTitle("刚刚完成的作品")
                Text(
                    work.title,
                    style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Medium),
                )
                if (work.note.isNotBlank()) Text(work.note, style = MaterialTheme.typography.bodyLarge)
                work.imageUrl?.let { url ->
                    RemoteImage(url, Modifier.fillMaxWidth().height(200.dp))
                }
            }
        }
    }
    if (state.work != null) {
        QuietButton("补一句话或加张照片", enabled = !session.busy) { editing = true }
    }
    BigButton("看看我的作品", enabled = !session.busy) {
        session.launch(scope) { session.refreshWorks() }
    }
    QuietButton("再许一个愿望", enabled = !session.busy) { session.openInput() }
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }
    if (editing) {
        state.work?.let { work ->
            WorkEditDialog(work, session, scope) { editing = false }
        }
    }
}

@Composable
private fun WorksScreen(state: Screen.Works, session: ShiyuanSession, scope: CoroutineScope) {
    var editing by remember { mutableStateOf<WorkItem?>(null) }
    ScreenTitle("我的作品")
    if (state.items.isEmpty()) {
        Text("还没有作品。做完一件，这里就会记下来。", style = MaterialTheme.typography.bodyLarge)
    } else {
        var lastDay = ""
        state.items.forEach { work ->
            val day = work.completedAt
            if (day.isNotBlank() && day != lastDay) {
                SectionTitle(formatDay(day))
                lastDay = day
            }
            ShiyuanCard {
                Column(
                    modifier = Modifier.padding(ShiyuanDimens.cardPadding),
                    verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapSm),
                ) {
                    Text(
                        work.title,
                        style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Medium),
                    )
                    if (work.note.isNotBlank()) Text(work.note, style = MaterialTheme.typography.bodyLarge)
                    work.imageUrl?.let { url ->
                        RemoteImage(url, Modifier.fillMaxWidth().height(200.dp))
                    }
                    Spacer(modifier = Modifier.height(ShiyuanDimens.gapSm))
                    QuietButton("补一句话或加张照片", enabled = !session.busy) { editing = work }
                }
            }
        }
    }
    BigButton("刷新", enabled = !session.busy) {
        session.launch(scope) { session.refreshWorks() }
    }
    QuietButton("回首页", enabled = !session.busy) { session.goHome() }
    editing?.let { work ->
        WorkEditDialog(work, session, scope) { editing = null }
    }
}

@Composable
private fun WorkEditDialog(
    work: WorkItem,
    session: ShiyuanSession,
    scope: CoroutineScope,
    onClose: () -> Unit,
) {
    var note by remember(work.workId) { mutableStateOf(work.note) }
    var picked by remember(work.workId) { mutableStateOf<PickedPhoto?>(null) }
    val context = LocalContext.current
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            scope.launch {
                val photo = withContext(Dispatchers.IO) { loadPickedPhoto(context, uri) }
                if (photo != null) {
                    picked = photo
                } else {
                    Toast.makeText(
                        context,
                        "这张照片读不出来或太大了，请换一张 5MB 以内的照片",
                        Toast.LENGTH_SHORT,
                    ).show()
                }
            }
        }
    }
    AlertDialog(
        onDismissRequest = onClose,
        title = {
            Text(
                "补一句话或加张照片",
                style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Medium),
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(ShiyuanDimens.gapMd)) {
                Text(
                    work.title,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedTextField(
                    value = note,
                    onValueChange = { if (it.length <= MAX_NOTE_CHARS) note = it },
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = ShiyuanDimens.buttonHeight),
                    label = { Text("想记一句就写在这里") },
                    textStyle = MaterialTheme.typography.bodyLarge,
                )
                picked?.bitmap?.let { bitmap ->
                    Image(
                        bitmap = bitmap,
                        contentDescription = "选好的照片",
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(160.dp),
                        contentScale = ContentScale.Crop,
                    )
                }
                QuietButton(
                    label = if (picked == null) "加一张照片" else "换一张照片",
                    enabled = !session.busy,
                ) {
                    picker.launch("image/*")
                }
                BigButton("保存", enabled = !session.busy) {
                    session.launch(scope) {
                        session.updateWork(work.workId, note, picked)
                        onClose()
                    }
                }
                QuietButton("不改了", enabled = !session.busy) { onClose() }
            }
        },
        confirmButton = {},
    )
}

@Composable
private fun FailedScreen(state: Screen.Failed, session: ShiyuanSession) {
    ScreenTitle("出了点小问题")
    Text(state.message, style = MaterialTheme.typography.bodyLarge)
    BigButton("回到刚才那页") { session.backTo(state.back) }
    QuietButton("回首页") { session.goHome() }
}

@Composable
private fun BigButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = ShiyuanDimens.primaryActionHeight),
        shape = MaterialTheme.shapes.medium,
    ) {
        Text(label, style = MaterialTheme.typography.labelLarge)
    }
}

@Composable
private fun QuietButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
    OutlinedButton(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = ShiyuanDimens.buttonHeight),
        shape = MaterialTheme.shapes.medium,
    ) {
        Text(label, style = MaterialTheme.typography.labelLarge)
    }
}

private fun loadPickedPhoto(context: Context, uri: Uri): PickedPhoto? = runCatching {
    val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: return null
    if (bytes.isEmpty() || bytes.size > MAX_PHOTO_BYTES) return null
    val mime = context.contentResolver.getType(uri) ?: "image/jpeg"
    val filename = "photo." + when (mime) {
        "image/png" -> "png"
        "image/webp" -> "webp"
        else -> "jpg"
    }
    PickedPhoto(bytes, mime, filename, BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap())
}.getOrNull()

@Composable
private fun RemoteImage(url: String, modifier: Modifier = Modifier) {
    val bitmap by produceState<ImageBitmap?>(initialValue = null, key1 = url) {
        value = withContext(Dispatchers.IO) {
            runCatching {
                val bytes = ShiyuanApi.getBytes(url)
                BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
            }.getOrNull()
        }
    }
    val image = bitmap
    if (image != null) {
        Image(
            bitmap = image,
            contentDescription = "作品照片",
            modifier = modifier,
            contentScale = ContentScale.Crop,
        )
    }
}
