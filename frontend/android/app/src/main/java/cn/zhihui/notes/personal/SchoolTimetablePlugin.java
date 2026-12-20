package cn.zhihui.notes.personal;

import android.app.Activity;
import android.content.Intent;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import org.json.JSONObject;

@CapacitorPlugin(name = "SchoolTimetable")
public class SchoolTimetablePlugin extends Plugin {
    private boolean importing;

    @PluginMethod public void importTimetable(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            if (importing) { call.reject("教务导入正在进行，请先完成或关闭当前页面。"); return; }
            try {
                new SchoolImportDraftStore(getContext()).prune();
                importing = true;
                startActivityForResult(call, new Intent(getContext(), SchoolTimetableActivity.class), "importResult");
            } catch (RuntimeException failure) {
                importing = false;
                call.reject("无法打开教务系统，请重试或使用文件导入。");
            }
        });
    }

    @ActivityCallback private void importResult(PluginCall call, ActivityResult result) {
        importing = false;
        if (call == null) return;
        JSObject response = new JSObject();
        if (result.getResultCode() != Activity.RESULT_OK || result.getData() == null) {
            response.put("cancelled", true);
            call.resolve(response);
            return;
        }
        try {
            JSONObject raw = new SchoolImportDraftStore(getContext()).consume(result.getData().getStringExtra("importToken"));
            response.put("cancelled", false);
            response.put("raw", new JSObject(raw.toString()));
            call.resolve(response);
        } catch (Exception invalid) {
            call.reject("导入预览无法读取，已有课表没有改变。请重试。");
        }
    }
}
