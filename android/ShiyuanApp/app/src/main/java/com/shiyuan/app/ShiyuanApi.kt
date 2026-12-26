package com.shiyuan.app

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

class ApiError(val code: String, message: String) : Exception(message)

object ShiyuanApi {
    private const val TIMEOUT_MS = 15_000
    // 后端还要转发给语音识别服务（后端自己超时 30 秒），这里给足余量
    private const val TRANSCRIBE_TIMEOUT_MS = 45_000

    var token: String? = null
    var baseUrl: String? = null

    private fun endpoint(path: String): URL =
        URL((baseUrl ?: BuildConfig.API_BASE).trimEnd('/') + path)

    fun post(path: String, body: JSONObject? = null): JSONObject = send("POST", path, body)

    fun get(path: String): JSONObject = send("GET", path, null)

    fun patch(path: String, body: JSONObject? = null): JSONObject = send("PATCH", path, body)

    private fun send(method: String, path: String, body: JSONObject?): JSONObject {
        val conn = endpoint(path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = method
            conn.connectTimeout = TIMEOUT_MS
            conn.readTimeout = TIMEOUT_MS
            conn.setRequestProperty("Accept", "application/json")
            token?.let { conn.setRequestProperty("Authorization", "Bearer $it") }
            if (body != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            return readJson(conn)
        } finally {
            conn.disconnect()
        }
    }

    fun upload(
        path: String,
        bytes: ByteArray,
        filename: String,
        mime: String,
        readTimeoutMs: Int = TIMEOUT_MS,
    ): JSONObject {
        val boundary = "----shiyuan" + System.currentTimeMillis()
        val head = (
            "--$boundary\r\n" +
                "Content-Disposition: form-data; name=\"file\"; filename=\"$filename\"\r\n" +
                "Content-Type: $mime\r\n\r\n"
            ).toByteArray(Charsets.UTF_8)
        val tail = "\r\n--$boundary--\r\n".toByteArray(Charsets.UTF_8)
        val conn = endpoint(path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = "POST"
            conn.connectTimeout = TIMEOUT_MS
            conn.readTimeout = readTimeoutMs
            conn.doOutput = true
            conn.setRequestProperty("Accept", "application/json")
            conn.setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            token?.let { conn.setRequestProperty("Authorization", "Bearer $it") }
            conn.outputStream.use { out ->
                out.write(head)
                out.write(bytes)
                out.write(tail)
            }
            return readJson(conn)
        } finally {
            conn.disconnect()
        }
    }

    fun transcribe(bytes: ByteArray, filename: String, mime: String): JSONObject =
        upload("/api/v1/asr/transcriptions", bytes, filename, mime, readTimeoutMs = TRANSCRIBE_TIMEOUT_MS)

    fun getBytes(path: String): ByteArray {
        val conn = endpoint(path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = "GET"
            conn.connectTimeout = TIMEOUT_MS
            conn.readTimeout = TIMEOUT_MS
            token?.let { conn.setRequestProperty("Authorization", "Bearer $it") }
            val status = conn.responseCode
            if (status !in 200..299) throw ApiError("HTTP_$status", "照片没取回来，请稍后再试")
            return conn.inputStream.use { it.readBytes() }
        } finally {
            conn.disconnect()
        }
    }

    private fun readJson(conn: HttpURLConnection): JSONObject {
        val status = conn.responseCode
        val stream = if (status in 200..299) conn.inputStream else conn.errorStream
        val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
        val json = runCatching { if (text.isBlank()) JSONObject() else JSONObject(text) }
            .getOrElse { JSONObject() }
        if (status !in 200..299) {
            val err = json.optJSONObject("error")
            throw ApiError(
                err?.optString("code") ?: "HTTP_$status",
                err?.optString("message") ?: "服务暂时没响应，请稍后再试",
            )
        }
        return json
    }
}
