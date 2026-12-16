package com.lowevpn.cameroon

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class ApiException(message: String, val code: Int) : Exception(message)

/**
 * Authenticated HTTPS client for the LoweVPN Cameroon portal.
 * Session tokens and VPN configs are stored in EncryptedSharedPreferences,
 * never in the APK or in ordinary SharedPreferences.
 */
class ApiClient(context: Context, baseUrl: String) {

    private val base = baseUrl.trimEnd('/')
    private val http = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build()

    private val masterKey = MasterKey.Builder(context)
        .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
        .build()

    private val secure: SharedPreferences = EncryptedSharedPreferences.create(
        context,
        "lowevpn_secure",
        masterKey,
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
    )

    suspend fun login(phone: String, password: String): JSONObject {
        val payload = JSONObject()
            .put("phone", phone.trim())
            .put("password", password)
        val result = request("/auth/login", "POST", payload, authenticated = false)
        result.optString("access_token").takeIf { it.isNotBlank() }?.let { saveToken(it) }
            ?: throw ApiException("missing_access_token", 200)
        return result
    }

    suspend fun dashboard(): JSONObject = request("/dashboard")

    suspend fun vpnStatus(): JSONObject = request("/vpn/status")

    suspend fun provision(): JSONObject = request("/vpn/provision", "POST", JSONObject())

    suspend fun vpnConfig(accountId: Int): JSONObject = request("/vpn/config/$accountId")

    suspend fun devicePublicKey(): JSONObject = request("/me/vpn-public-key")

    fun saveToken(token: String) = secure.edit().putString(KEY_TOKEN, token).apply()

    fun clearToken() = secure.edit().remove(KEY_TOKEN).apply()

    fun token(): String? = secure.getString(KEY_TOKEN, null)

    fun isAuthenticated(): Boolean = !token().isNullOrBlank()

    fun saveConfig(config: String) = secure.edit().putString(KEY_CONFIG, config).apply()

    fun savedConfig(): String? = secure.getString(KEY_CONFIG, null)

    fun clearConfig() = secure.edit().remove(KEY_CONFIG).apply()

    /** Client-side preflight. Only node telemetry can prove an actual tunnel. */
    fun preflight(dashboard: JSONObject, status: JSONObject): Preflight {
        val subscription = dashboard.optJSONObject("subscription")
            ?: return Preflight(false, "NO_ACTIVE_SUBSCRIPTION")
        if (subscription.optString("status") != "active") {
            return Preflight(false, "SUBSCRIPTION_${subscription.optString("status").uppercase()}")
        }
        if (subscription.optDouble("data_remaining_gb", 0.0) <= 0.0) {
            return Preflight(false, "DATA_EXHAUSTED")
        }
        val state = status.optString("state", "NOT_CONNECTED")
        if (state == "FAILED") return Preflight(false, "NODE_FAILED")
        return Preflight(true, state)
    }

    data class Preflight(val allowed: Boolean, val state: String)

    private suspend fun request(
        path: String,
        method: String = "GET",
        body: JSONObject? = null,
        authenticated: Boolean = true,
    ): JSONObject = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url(base + path)
        if (authenticated) token()?.let { builder.header("Authorization", "Bearer $it") }
        val media = JSON.toMediaType()
        when (method) {
            "POST" -> builder.post((body ?: JSONObject()).toString().toRequestBody(media))
            "PATCH" -> builder.patch((body ?: JSONObject()).toString().toRequestBody(media))
            "DELETE" -> builder.delete()
            else -> builder.get()
        }
        http.newCall(builder.build()).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                val detail = runCatching { JSONObject(text).optString("detail") }.getOrDefault(text)
                throw ApiException(detail.ifBlank { "HTTP ${response.code}" }, response.code)
            }
            if (text.isBlank()) JSONObject() else JSONObject(text)
        }
    }

    companion object {
        private val JSON = "application/json; charset=utf-8"
        private const val KEY_TOKEN = "access_token"
        private const val KEY_CONFIG = "vpn_config"
    }
}
