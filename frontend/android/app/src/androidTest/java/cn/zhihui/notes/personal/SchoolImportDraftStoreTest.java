package cn.zhihui.notes.personal;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.json.JSONArray;
import org.json.JSONObject;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class SchoolImportDraftStoreTest {
    private JSONObject raw() throws Exception {
        return new JSONObject().put("adapterVersion","synthetic-1").put("semester","2026-2027-1")
            .put("complete",true).put("declaredCourseCount",0).put("rows",new JSONArray());
    }
    @Test public void draftIsValidatedAndConsumedExactlyOnce() throws Exception {
        SchoolImportDraftStore store = new SchoolImportDraftStore(InstrumentationRegistry.getInstrumentation().getTargetContext());
        String token = store.stage(raw());
        assertEquals(raw().toString(),store.consume(token).toString());
        try { store.consume(token); fail("Token must be one-use"); } catch (Exception expected) {}
    }
    @Test public void privateOrIncompletePayloadIsRejectedBeforeWriting() throws Exception {
        for (JSONObject value : new JSONObject[]{raw().put("cookie","synthetic"),raw().put("complete",false),raw().put("declaredCourseCount",1)}) {
            try { SchoolImportDraftStore.validate(value); fail("Invalid payload accepted"); } catch (Exception expected) {}
        }
    }
    @Test public void arbitraryCachePathsCannotBeConsumed() throws Exception {
        SchoolImportDraftStore store = new SchoolImportDraftStore(InstrumentationRegistry.getInstrumentation().getTargetContext());
        for (String token : new String[]{"../personal-state","", "not-a-token"}) {
            try { store.consume(token); fail("Invalid token accepted"); } catch (Exception expected) {}
        }
    }
}
