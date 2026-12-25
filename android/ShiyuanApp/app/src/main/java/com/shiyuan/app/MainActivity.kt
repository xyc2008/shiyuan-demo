package com.shiyuan.app

import android.content.Context
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

private data class Candidate(val taskId: String, val code: String, val title: String, val reason: String)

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

private data class Suggestion(val adjustmentId: String, val message: String)

private data class WorkItem(val title: String, val imageUrl: String?)

private class PickedPhoto(
    val bytes: ByteArray,
    val mime: String,
    val filename: String,
    val bitmap: ImageBitmap?,
)

private sealed interface Screen {
    data object Input : Screen
    data class Clarify(val question: String, val options: List<Pair<String, String>>) : Screen
    data class Candidates(val fallback: Boolean, val items: List<Candidate>) : Screen
    data class DoTask(val card: TaskCard, val suggestion: Suggestion?) : Screen
    data class Done(val works: List<WorkItem>) : Screen
    data class Failed(val message: String) : Screen
}

private fun JSONObject.text(key: String): String = if (isNull(key)) "" else optString(key, "")

private class ShiyuanSession {
    var screen by mutableStateOf<Screen>(Screen.Input)
        private set
    var busy by mutableStateOf(false)
        private set

    private var token: String? = null
    private var wishId: String? = null
    private var attemptId: String? = null
    private var attemptItemId: String? = null

    fun launch(scope: CoroutineScope, block: suspend () -> Unit) {
        if (busy) return
        busy = true
        scope.launch {
            try {
                block()
            } catch (e: Exception) {
                screen = Screen.Failed(e.message ?: "出了点问题，请再试一次")
            } finally {
                busy = false
            }
        }
    }

    fun reset() {
        wishId = null
        attemptId = null
        attemptItemId = null
        screen = Screen.Input
    }

    private suspend fun <T> io(block: () -> T): T = withContext(Dispatchers.IO) { block() }

    private suspend fun ensureToken() {
        if (token != null) return
        val resp = io { ShiyuanApi.post("/api/v1/users/anonymous") }
        val fresh = resp.getString("access_token")
        token = fresh
        ShiyuanApi.token = fresh
    }

    suspend fun submitWish(content: String) {
        ensureToken()
        val wish = io {
            ShiyuanApi.post(
                "/api/v1/wishes",
                JSONObject().put("content", content).put("input_mode", "TEXT"),
            )
        }
        wishId = wish.getString("wish_id")
        val clarification = wish.optJSONObject("clarification")
        if (wish.getString("status") == "NEEDS_CLARIFICATION" && clarification != null) {
            val options = ArrayList<Pair<String, String>>()
            val array = clarification.getJSONArray("options")
            for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                options.add(item.getString("value") to item.getString("label"))
            }
            screen = Screen.Clarify(clarification.getString("question_text"), options)
        } else {
            loadCandidates()
        }
    }

    suspend fun answer(value: String?) {
        val id = wishId ?: return
        val body = if (value == null) JSONObject().put("skipped", true) else JSONObject().put("selected_value", value)
        io { ShiyuanApi.post("/api/v1/wishes/$id/clarifications", body) }
        loadCandidates()
    }

    private suspend fun loadCandidates() {
        val id = wishId ?: return
        val rec = io { ShiyuanApi.get("/api/v1/wishes/$id/recommendations") }
        val items = ArrayList<Candidate>()
        val array = rec.getJSONArray("candidates")
        for (i in 0 until array.length()) {
            val item = array.getJSONObject(i)
            items.add(
                Candidate(
                    taskId = item.getString("task_id"),
                    code = item.getString("code"),
                    title = item.getString("title"),
                    reason = item.text("reason"),
                )
            )
        }
        screen = Screen.Candidates(rec.optBoolean("fallback"), items)
    }

    suspend fun startPlan(taskId: String) {
        val id = wishId ?: return
        val plan = io {
            ShiyuanApi.post("/api/v1/plans", JSONObject().put("wish_id", id).put("start_task_id", taskId))
        }
        loadCurrent(plan.getString("plan_id"))
    }

    private suspend fun loadCurrent(planId: String) {
        val current = io { ShiyuanApi.get("/api/v1/plans/$planId/current-task") }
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
        val attempt = io { ShiyuanApi.post("/api/v1/attempts", JSONObject().put("plan_item_id", card.planItemId)) }
        val fresh = attempt.getString("attempt_id")
        attemptId = fresh
        attemptItemId = card.planItemId
        return fresh
    }

    suspend fun complete(card: TaskCard, rating: String, note: String, photo: PickedPhoto?) {
        val id = ensureAttempt(card)
        val body = JSONObject().put("self_rating", rating)
        if (note.isNotBlank()) body.put("note", note)
        if (photo != null) {
            val asset = io { ShiyuanApi.upload("/api/v1/assets", photo.bytes, photo.filename, photo.mime) }
            body.put("image_asset_id", asset.getString("asset_id"))
        }
        val result = io { ShiyuanApi.post("/api/v1/attempts/$id/complete", body) }
        attemptId = null
        attemptItemId = null
        val next = result.optJSONObject("next")
        if (next == null) {
            val works = io { ShiyuanApi.get("/api/v1/works") }
            val items = ArrayList<WorkItem>()
            val array = works.optJSONArray("items")
            if (array != null) for (i in 0 until array.length()) {
                val item = array.getJSONObject(i)
                val imageUrl = if (item.isNull("image_url")) null else item.optString("image_url").ifEmpty { null }
                items.add(WorkItem(item.text("title"), imageUrl))
            }
            screen = Screen.Done(items)
        } else {
            screen = Screen.DoTask(readCard(next, card.planId, card.total), null)
        }
    }

    suspend fun reportTooHard(card: TaskCard) {
        val id = ensureAttempt(card)
        val result = io {
            ShiyuanApi.post("/api/v1/attempts/$id/feedback", JSONObject().put("self_rating", "TOO_HARD"))
        }
        val suggestion = result.optJSONObject("suggestion")
        screen = Screen.DoTask(card, suggestion?.let { readSuggestion(it) })
    }

    suspend fun giveUp(card: TaskCard) {
        val id = ensureAttempt(card)
        val result = io { ShiyuanApi.post("/api/v1/attempts/$id/abandon", JSONObject()) }
        attemptId = null
        attemptItemId = null
        val suggestion = result.optJSONObject("suggestion")
        screen = Screen.DoTask(card, suggestion?.let { readSuggestion(it) })
    }

    suspend fun decide(card: TaskCard, adjustmentId: String, decision: String) {
        io { ShiyuanApi.post("/api/v1/difficulty-decisions/$adjustmentId", JSONObject().put("decision", decision)) }
        attemptId = null
        attemptItemId = null
        loadCurrent(card.planId)
    }

    private fun readSuggestion(json: JSONObject) =
        Suggestion(json.getString("adjustment_id"), json.text("message"))
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    ShiyuanRoot()
                }
            }
        }
    }
}

@Composable
private fun ShiyuanRoot() {
    val session = remember { ShiyuanSession() }
    val scope = rememberCoroutineScope()
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        when (val state = session.screen) {
            is Screen.Input -> InputScreen(session, scope)
            is Screen.Clarify -> ClarifyScreen(state, session, scope)
            is Screen.Candidates -> CandidatesScreen(state, session, scope)
            is Screen.DoTask -> DoTaskScreen(state, session, scope)
            is Screen.Done -> DoneScreen(state, session)
            is Screen.Failed -> FailedScreen(state, session)
        }
        if (session.busy) {
            CircularProgressIndicator(modifier = Modifier.padding(top = 8.dp))
        }
    }
}

@Composable
private fun InputScreen(session: ShiyuanSession, scope: CoroutineScope) {
    var content by remember { mutableStateOf("") }
    Text("拾愿", fontSize = 30.sp, fontWeight = FontWeight.Bold)
    Text("您想做成一件什么事？说给我听听。", fontSize = 22.sp)
    OutlinedTextField(
        value = content,
        onValueChange = { content = it },
        modifier = Modifier.fillMaxWidth(),
        minLines = 3,
        textStyle = LocalTextStyle.current.copy(fontSize = 22.sp),
    )
    BigButton("就说这一句", enabled = content.isNotBlank() && !session.busy) {
        session.launch(scope) { session.submitWish(content.trim()) }
    }
    Text("比如：我想在阳台上种点花，让我妈高兴高兴", fontSize = 16.sp)
}

@Composable
private fun ClarifyScreen(state: Screen.Clarify, session: ShiyuanSession, scope: CoroutineScope) {
    Text("还差一句话", fontSize = 16.sp)
    Text(state.question, fontSize = 26.sp, fontWeight = FontWeight.Bold)
    state.options.forEach { (value, label) ->
        BigButton(label, enabled = !session.busy) {
            session.launch(scope) { session.answer(value) }
        }
    }
    QuietButton("说不清，先跳过", enabled = !session.busy) {
        session.launch(scope) { session.answer(null) }
    }
}

@Composable
private fun CandidatesScreen(state: Screen.Candidates, session: ShiyuanSession, scope: CoroutineScope) {
    Text("我想到这几件事，您挑一件", fontSize = 26.sp, fontWeight = FontWeight.Bold)
    if (state.fallback) {
        Text("这个我还在学，先给您几件通用的入门小事。", fontSize = 17.sp)
    }
    state.items.forEach { candidate ->
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text("${candidate.code}　${candidate.title}", fontSize = 21.sp, fontWeight = FontWeight.Bold)
                if (candidate.reason.isNotBlank()) Text(candidate.reason, fontSize = 17.sp)
                Button(
                    onClick = { session.launch(scope) { session.startPlan(candidate.taskId) } },
                    enabled = !session.busy,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(56.dp),
                ) {
                    Text("就做这一件", fontSize = 19.sp)
                }
            }
        }
    }
}

@Composable
private fun DoTaskScreen(state: Screen.DoTask, session: ShiyuanSession, scope: CoroutineScope) {
    val card = state.card
    var note by remember(card.planItemId, card.variantNo) { mutableStateOf("") }
    var picked by remember(card.planItemId, card.variantNo) { mutableStateOf<PickedPhoto?>(null) }
    val context = LocalContext.current
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            scope.launch {
                val photo = withContext(Dispatchers.IO) { loadPickedPhoto(context, uri) }
                if (photo != null) picked = photo
            }
        }
    }

    Text("第 ${card.position} 件　共 ${card.total} 件", fontSize = 16.sp)
    Text(card.title, fontSize = 28.sp, fontWeight = FontWeight.Bold)
    if (card.variantNo > 1) Text("这一次换了一种讲法", fontSize = 17.sp)
    if (card.explanationText.isNotBlank()) Text(card.explanationText, fontSize = 20.sp)

    if (card.actionText.isNotBlank()) {
        Text("怎么做", fontSize = 16.sp, fontWeight = FontWeight.Bold)
        Text(card.actionText, fontSize = 22.sp)
    }
    if (card.criteriaText.isNotBlank()) {
        Text("做完的样子", fontSize = 16.sp, fontWeight = FontWeight.Bold)
        Text(card.criteriaText, fontSize = 20.sp)
    }
    if (card.materials.isNotEmpty()) {
        Text("手边要有：" + card.materials.joinToString("、"), fontSize = 17.sp)
    }

    state.suggestion?.let { suggestion ->
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text("我的建议", fontSize = 16.sp, fontWeight = FontWeight.Bold)
                Text(suggestion.message, fontSize = 21.sp)
                BigButton("好，就听这个建议", enabled = !session.busy) {
                    session.launch(scope) { session.decide(card, suggestion.adjustmentId, "ACCEPT") }
                }
                QuietButton("还是按原来的做", enabled = !session.busy) {
                    session.launch(scope) { session.decide(card, suggestion.adjustmentId, "DECLINE") }
                }
            }
        }
    }

    OutlinedTextField(
        value = note,
        onValueChange = { note = it },
        modifier = Modifier.fillMaxWidth(),
        label = { Text("想记一句就写在这里") },
        textStyle = LocalTextStyle.current.copy(fontSize = 19.sp),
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
    QuietButton("有点难，帮帮我", enabled = !session.busy) {
        session.launch(scope) { session.reportTooHard(card) }
    }
    QuietButton("先不做了", enabled = !session.busy) {
        session.launch(scope) { session.giveUp(card) }
    }
}

@Composable
private fun DoneScreen(state: Screen.Done, session: ShiyuanSession) {
    Text("这一轮做完了", fontSize = 28.sp, fontWeight = FontWeight.Bold)
    if (state.works.isEmpty()) {
        Text("还没有作品，没关系。", fontSize = 20.sp)
    } else {
        Text("我的作品", fontSize = 16.sp, fontWeight = FontWeight.Bold)
        state.works.forEach { work ->
            Text("· ${work.title}", fontSize = 20.sp)
            work.imageUrl?.let { url ->
                RemoteImage(url, Modifier.fillMaxWidth().height(180.dp))
            }
        }
    }
    BigButton("再许一个愿望") { session.reset() }
}

@Composable
private fun FailedScreen(state: Screen.Failed, session: ShiyuanSession) {
    Text("出了点小问题", fontSize = 26.sp, fontWeight = FontWeight.Bold)
    Text(state.message, fontSize = 20.sp)
    BigButton("回到开头") { session.reset() }
}

@Composable
private fun BigButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier
            .fillMaxWidth()
            .height(64.dp),
    ) {
        Text(label, fontSize = 21.sp, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun QuietButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
    OutlinedButton(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier
            .fillMaxWidth()
            .height(56.dp),
    ) {
        Text(label, fontSize = 19.sp)
    }
}

private fun loadPickedPhoto(context: Context, uri: Uri): PickedPhoto? = runCatching {
    val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: return null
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
