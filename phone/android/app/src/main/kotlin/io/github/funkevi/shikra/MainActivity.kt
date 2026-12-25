package io.github.funkevi.shikra

import android.content.Intent
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

/** Hands the address you shared from another app to the pages. */
class MainActivity : FlutterActivity() {
    private var shared: String? = null
    private var pages: MethodChannel? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        if (savedInstanceState == null) take(intent)
        super.onCreate(savedInstanceState)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        pages = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "shikra/shared").apply {
            setMethodCallHandler { call, result ->
                if (call.method == "take") result.success(shared).also { shared = null } else result.notImplemented()
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        take(intent)
        shared?.let { pages?.invokeMethod("shared", it) }
        shared = null
    }

    private fun take(intent: Intent?) {
        if (intent?.action == Intent.ACTION_SEND && intent.type == "text/plain") shared = intent.getStringExtra(Intent.EXTRA_TEXT)?.take(2000)
    }
}
