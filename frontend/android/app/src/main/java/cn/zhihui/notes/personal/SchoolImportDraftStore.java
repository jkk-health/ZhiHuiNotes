package cn.zhihui.notes.personal;

import android.content.Context;
import android.util.AtomicFile;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Iterator;
import java.util.UUID;

/** Temporary minimal course JSON; no account, HTML, URL or session data. */
final class SchoolImportDraftStore {
    private final File cache;
    SchoolImportDraftStore(Context context) { cache = context.getCacheDir(); }
    private File path(String token) throws Exception {
        if (token == null || !token.matches("[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")) throw new Exception("invalid_token");
        File result = new File(cache, "school-import-" + token + ".json");
        if (!cache.getCanonicalFile().equals(result.getCanonicalFile().getParentFile())) throw new Exception("invalid_path");
        return result;
    }
    private static void keys(JSONObject object, String... allowed) throws Exception {
        java.util.Set<String> names = new java.util.HashSet<>(java.util.Arrays.asList(allowed));
        Iterator<String> keys = object.keys();
        while (keys.hasNext()) if (!names.contains(keys.next())) throw new Exception("unknown_field");
        for (String name : allowed) if (!object.has(name)) throw new Exception("missing_field");
    }
    private static void text(JSONObject object, String key, int max, boolean empty) throws Exception {
        Object value = object.get(key);
        if (!(value instanceof String) || ((String)value).length() > max || (!empty && ((String)value).trim().isEmpty())) throw new Exception("invalid_text");
    }
    static void validate(JSONObject raw) throws Exception {
        keys(raw, "adapterVersion", "semester", "complete", "declaredCourseCount", "rows");
        text(raw, "adapterVersion", 64, false);
        if (!"2026-2027-1".equals(raw.get("semester")) || !Boolean.TRUE.equals(raw.get("complete")) || !(raw.get("declaredCourseCount") instanceof Integer)) throw new Exception("invalid_metadata");
        JSONArray rows = raw.getJSONArray("rows");
        if (rows.length() > 500 || raw.getInt("declaredCourseCount") != rows.length()) throw new Exception("incomplete");
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.getJSONObject(i);
            keys(row, "courseText", "teachingGroupCode", "selectionStatus", "scheduleText");
            text(row, "courseText", 200, false); text(row, "teachingGroupCode", 128, false);
            text(row, "scheduleText", 10000, true);
            if (!"选中".equals(row.get("selectionStatus"))) throw new Exception("invalid_selection");
        }
        if (raw.toString().getBytes(StandardCharsets.UTF_8).length > SchoolTimetablePolicy.MAX_BYTES) throw new Exception("too_large");
    }
    String stage(JSONObject raw) throws Exception {
        validate(raw);
        String token = UUID.randomUUID().toString();
        AtomicFile file = new AtomicFile(path(token)); FileOutputStream output = null;
        try {
            output = file.startWrite(); output.write(raw.toString().getBytes(StandardCharsets.UTF_8)); file.finishWrite(output);
            return token;
        } catch (Exception failure) { if (output != null) file.failWrite(output); throw failure; }
    }
    JSONObject consume(String token) throws Exception {
        File file = path(token);
        try (FileInputStream input = new FileInputStream(file); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096]; int count;
            while ((count = input.read(buffer)) != -1) {
                if (output.size() + count > SchoolTimetablePolicy.MAX_BYTES) throw new Exception("too_large");
                output.write(buffer, 0, count);
            }
            JSONObject raw = new JSONObject(output.toString(StandardCharsets.UTF_8.name())); validate(raw); return raw;
        } finally { if (file.exists() && !file.delete()) throw new Exception("draft_cleanup_failed"); }
    }
    void prune() {
        File[] files = cache.listFiles(); if (files == null) return;
        long cutoff = System.currentTimeMillis() - 30 * 60 * 1000;
        for (File file : files) if (file.getName().matches("school-import-[a-f0-9-]+\\.json(?:\\.bak|\\.new)?") && file.lastModified() < cutoff) file.delete();
    }
}
