package com.messageorganizer.message_organizer

import android.app.Activity
import android.content.Intent
import android.os.StatFs
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File

/**
 * Flutter 与安卓原生代码的桥。
 *
 * 只做两件 Dart 做不到的事：
 * 1. 弹出系统“保存文件”界面（ACTION_CREATE_DOCUMENT）；
 * 2. 查询目录可用空间（StatFs）。
 *
 * 为什么不把备份文件字节直接传给原生：
 * 备份可能几十 MB，通过方法通道复制会多占一份内存；
 * 传文件路径，原生层用流复制到用户选的位置即可。
 */
class MainActivity : FlutterActivity() {

    private var pendingResult: MethodChannel.Result? = null
    private var pendingSourcePath: String? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, CHANNEL)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "saveAs" -> handleSaveAs(call, result)
                    "freeSpace" -> handleFreeSpace(call, result)
                    else -> result.notImplemented()
                }
            }
    }

    private fun handleSaveAs(
        call: io.flutter.plugin.common.MethodCall,
        result: MethodChannel.Result,
    ) {
        val sourcePath = call.argument<String>("sourcePath")
        val fileName = call.argument<String>("fileName")
        if (sourcePath.isNullOrBlank() || fileName.isNullOrBlank()) {
            result.error("INVALID_ARGS", "缺少文件路径或文件名", null)
            return
        }
        if (!File(sourcePath).isFile) {
            result.error("FILE_NOT_FOUND", "待保存的备份文件不存在", null)
            return
        }
        if (pendingResult != null) {
            result.error("BUSY", "已有保存操作正在进行", null)
            return
        }

        pendingResult = result
        pendingSourcePath = sourcePath
        val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "application/octet-stream"
            putExtra(Intent.EXTRA_TITLE, fileName)
        }
        startActivityForResult(intent, SAVE_FILE_REQUEST)
    }

    private fun handleFreeSpace(
        call: io.flutter.plugin.common.MethodCall,
        result: MethodChannel.Result,
    ) {
        val path = call.argument<String>("path")
        if (path.isNullOrBlank()) {
            result.error("INVALID_ARGS", "缺少目录路径", null)
            return
        }
        try {
            val stat = StatFs(path)
            result.success(stat.availableBytes)
        } catch (error: Exception) {
            result.error("STAT_FAILED", error.message, null)
        }
    }

    @Deprecated("FlutterActivity 仍使用旧回调，保留以兼容当前 Flutter 版本")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != SAVE_FILE_REQUEST) {
            return
        }

        val result = pendingResult
        val sourcePath = pendingSourcePath
        pendingResult = null
        pendingSourcePath = null
        if (result == null) {
            return
        }

        val uri = data?.data
        if (resultCode != Activity.RESULT_OK || uri == null || sourcePath == null) {
            // 用户按返回键取消保存，不是错误。
            result.success(false)
            return
        }

        try {
            contentResolver.openOutputStream(uri)?.use { output ->
                File(sourcePath).inputStream().use { input ->
                    input.copyTo(output)
                }
            } ?: throw IllegalStateException("无法打开目标文件")
            result.success(true)
        } catch (error: Exception) {
            result.error("SAVE_FAILED", error.message, null)
        }
    }

    companion object {
        private const val CHANNEL = "message_organizer/files"
        private const val SAVE_FILE_REQUEST = 7101
    }
}
