package com.lowevpn.cameroon

import android.content.Intent
import android.net.VpnService
import android.os.ParcelFileDescriptor
import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancel

/**
 * Android VPNService skeleton.
 *
 * The system tunnel is established with the Android VPNService API. Packet
 * forwarding is deliberately NOT implemented here: it requires integrating a
 * maintained WireGuard/AmneziaWG userspace engine and a real LoweVPN node.
 * Until that integration exists, this service must not report a connected
 * tunnel to the portal.
 */
class LoweVpnService : VpnService() {

    private var tunnel: ParcelFileDescriptor? = null
    private val scope = CoroutineScope(Dispatchers.IO + Job())

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_CONNECT -> connect()
            ACTION_DISCONNECT -> disconnect()
        }
        return START_STICKY
    }

    private fun connect() {
        if (tunnel != null) return
        // Refuse to open a system tunnel without a portal-issued configuration.
        // The node token stays server-side; this app cannot report CONNECTED itself.
        if (ApiClient(this, getString(R.string.api_base)).savedConfig().isNullOrBlank()) {
            Log.w(TAG, "No portal-issued VPN config; refusing to establish a tunnel")
            stopSelf()
            return
        }
        tunnel = Builder()
            .setSession("LoweVPN Cameroon")
            .setMtu(1420)
            .addAddress("10.11.0.2", 32)
            .addDnsServer("1.1.1.1")
            .addDnsServer("8.8.8.8")
            .addRoute("0.0.0.0", 0)
            .addRoute("::", 0)
            .establish()

        if (tunnel == null) {
            Log.w(TAG, "VPN establishment was denied or unavailable")
            stopSelf()
            return
        }

        // TODO(phase-5): hand `tunnel` file descriptor to a maintained userspace
        // WireGuard/AmneziaWG engine, authenticate with the portal-issued config,
        // start a handshake watchdog and enforce expiry/quota disconnect.
        // Only the VPN node may POST to /node/session with X-Node-Token.
        Log.i(TAG, "System VPN interface established; data plane pending integration")
    }

    private fun disconnect() {
        tunnel?.close()
        tunnel = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        disconnect()
        scope.cancel()
        super.onDestroy()
    }

    companion object {
        private const val TAG = "LoweVpnService"
        const val ACTION_CONNECT = "com.lowevpn.cameroon.CONNECT"
        const val ACTION_DISCONNECT = "com.lowevpn.cameroon.DISCONNECT"
    }
}
