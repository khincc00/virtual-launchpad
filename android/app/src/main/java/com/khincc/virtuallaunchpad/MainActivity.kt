package com.khincc.virtuallaunchpad

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.os.Bundle
import android.text.InputType
import android.view.WindowInsets
import android.view.WindowManager
import android.webkit.JsResult
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.Toast

// APK ini hanya membuka launchpad yang jalan di PC Windows (virtual-launchpad.exe).
// Halaman, pesan MIDI (lewat server PC), dan koneksi OBS semuanya berada di PC.
class MainActivity : Activity() {

    private val prefs by lazy { getSharedPreferences("launchpad", Context.MODE_PRIVATE) }
    private lateinit var webView: WebView

    // Ukuran status bar dan navigasi dalam dp (sama dengan px CSS di WebView)
    private var safeTop = 0f
    private var safeBottom = 0f

    private fun applySafeArea() {
        if (!::webView.isInitialized) return
        webView.evaluateJavascript(
            "document.documentElement.style.setProperty('--safe-top','${safeTop}px');" +
                "document.documentElement.style.setProperty('--safe-bottom','${safeBottom}px');",
            null
        )
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        webView = WebView(this)
        setContentView(webView)

        webView.settings.javaScriptEnabled = true
        webView.settings.domStorageEnabled = true // pad disimpan di localStorage

        webView.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView?, url: String?) {
                applySafeArea()
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) {
                    Toast.makeText(this@MainActivity, "Tidak bisa terhubung ke PC. Periksa alamat IP.", Toast.LENGTH_LONG).show()
                    askForHost()
                }
            }
        }

        // targetSdk 36 memaksa edge-to-edge: status bar dan navigasi menutupi halaman.
        window.decorView.setOnApplyWindowInsetsListener { _, insets ->
            val bars = insets.getInsets(WindowInsets.Type.systemBars())
            val density = resources.displayMetrics.density
            safeTop = bars.top / density
            safeBottom = bars.bottom / density
            applySafeArea()
            insets
        }

        // confirm() dan alert() dari halaman (mis. pad dengan konfirmasi) harus tampil sebagai dialog
        webView.webChromeClient = object : WebChromeClient() {
            override fun onJsAlert(view: WebView?, url: String?, message: String?, result: JsResult?): Boolean {
                AlertDialog.Builder(this@MainActivity)
                    .setMessage(message.orEmpty())
                    .setPositiveButton("OK") { _, _ -> result?.confirm() }
                    .setOnCancelListener { result?.cancel() }
                    .show()
                return true
            }

            override fun onJsConfirm(view: WebView?, url: String?, message: String?, result: JsResult?): Boolean {
                AlertDialog.Builder(this@MainActivity)
                    .setMessage(message.orEmpty())
                    .setPositiveButton("OK") { _, _ -> result?.confirm() }
                    .setNegativeButton("Batal") { _, _ -> result?.cancel() }
                    .setOnCancelListener { result?.cancel() }
                    .show()
                return true
            }
        }

        val savedHost = prefs.getString("pc_host", null)
        if (savedHost.isNullOrBlank()) askForHost() else loadPc(savedHost)
    }

    private fun loadPc(host: String) {
        webView.loadUrl("http://$host:8080/")
    }

    private fun askForHost() {
        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT
            hint = "contoh: 192.168.1.20"
            setText(prefs.getString("pc_host", ""))
        }
        AlertDialog.Builder(this)
            .setTitle("Alamat PC Windows")
            .setMessage(
                "Isi IP PC yang menjalankan Virtual Launchpad.\n\n" +
                    "Cara cek: di PC buka Command Prompt lalu ketik ipconfig, " +
                    "pakai IPv4 Address dari adaptor Wi-Fi. HP dan PC harus di Wi-Fi yang sama."
            )
            .setView(input)
            .setCancelable(false)
            .setPositiveButton("Simpan") { _, _ ->
                val host = input.text.toString().trim()
                if (host.isEmpty()) {
                    askForHost()
                    return@setPositiveButton
                }
                prefs.edit().putString("pc_host", host).apply()
                loadPc(host)
            }
            .show()
    }
}
