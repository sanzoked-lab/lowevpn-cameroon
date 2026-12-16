package com.lowevpn.cameroon

import android.app.Activity
import android.content.Intent
import android.net.VpnService
import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch

class MainActivity : Activity() {

    companion object {
        private const val REQUEST_VPN_PERMISSION = 42
    }

    private lateinit var api: ApiClient
    private lateinit var statusText: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        statusText = findViewById(R.id.text_status)

        findViewById<Button>(R.id.button_sign_in).setOnClickListener { signIn() }
        findViewById<Button>(R.id.button_connect).setOnClickListener { connect() }
        findViewById<Button>(R.id.button_disconnect).setOnClickListener {
            startService(Intent(this, LoweVpnService::class.java).setAction(LoweVpnService.ACTION_DISCONNECT))
            statusText.text = "Tunnel interface closed."
        }
    }

    private fun client(): ApiClient {
        if (!::api.isInitialized) {
            val base = findViewById<EditText>(R.id.input_api_base).text.toString().ifBlank {
                getString(R.string.api_base)
            }
            api = ApiClient(this, base)
        }
        return api
    }

    private fun signIn() {
        val phone = findViewById<EditText>(R.id.input_phone).text.toString()
        val password = findViewById<EditText>(R.id.input_password).text.toString()
        lifecycleScope.launch {
            try {
                val result = client().login(phone, password)
                val user = result.optJSONObject("user")
                statusText.text = "Signed in as ${user?.optString("full_name") ?: user?.optString("phone") ?: phone}."
            } catch (error: Exception) {
                statusText.text = "Sign-in failed: ${error.message}"
            }
        }
    }

    private fun connect() {
        lifecycleScope.launch {
            try {
                if (!client().isAuthenticated()) {
                    statusText.text = "Sign in first."
                    return@launch
                }
                val dashboard = client().dashboard()
                val portalStatus = client().vpnStatus()
                val preflight = client().preflight(dashboard, portalStatus)
                if (!preflight.allowed) {
                    statusText.text = "Not allowed: ${preflight.state}"
                    return@launch
                }

                var accountId = dashboard.optInt("vpn_config_id", 0)
                if (accountId == 0) {
                    val provisioned = client().provision()
                    client().saveConfig(provisioned.optString("config_text"))
                    accountId = provisioned.optInt("id", 0)
                } else if (client().savedConfig().isNullOrBlank()) {
                    client().saveConfig(client().vpnConfig(accountId).optString("config_text"))
                }

                // Portal telemetry still says NOT_CONNECTED until a real node reports
                // a handshake. Never display CONNECTED from this client alone.
                statusText.text = "Portal preflight OK (${preflight.state}). Awaiting real node handshake."

                val prepare = VpnService.prepare(this@MainActivity)
                if (prepare != null) {
                    startActivityForResult(prepare, REQUEST_VPN_PERMISSION)
                } else {
                    startTunnel()
                }
            } catch (error: Exception) {
                statusText.text = "Connect failed: ${error.message}"
            }
        }
    }

    private fun startTunnel() {
        startService(Intent(this, LoweVpnService::class.java).setAction(LoweVpnService.ACTION_CONNECT))
        statusText.text = "Tunnel interface requested. Data plane integration is not enabled yet."
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQUEST_VPN_PERMISSION && resultCode == RESULT_OK) startTunnel()
    }
}
