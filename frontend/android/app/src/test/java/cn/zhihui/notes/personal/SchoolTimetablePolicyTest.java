package cn.zhihui.notes.personal;
import org.junit.Test;
import static org.junit.Assert.*;

public class SchoolTimetablePolicyTest {
    @Test public void onlyExactHttpsSchoolOriginIsAccepted() {
        assertTrue(SchoolTimetablePolicy.acceptsNavigation(SchoolTimetablePolicy.LOGIN));
        for (String value : new String[]{"http://xk.henu.edu.cn/a", "https://xk.henu.edu.cn.evil.test/a", "https://xk.henu.edu.cn@evil.test/a", "https://user@xk.henu.edu.cn/a", "https://xk.henu.edu.cn:444/a", "file:///a", "javascript:alert(1)", "https://xk.henu.edu.cn/../a", ""})
            assertFalse(value, SchoolTimetablePolicy.acceptsNavigation(value));
    }
    @Test public void readsOnlyKnownDocumentsAndCurrentNavigation() {
        assertTrue(SchoolTimetablePolicy.acceptsImportContainer("https://xk.henu.edu.cn/frame/homes.action"));
        assertTrue(SchoolTimetablePolicy.acceptsImportContainer(SchoolTimetablePolicy.PERSONAL));
        assertFalse(SchoolTimetablePolicy.acceptsImportContainer(SchoolTimetablePolicy.LOGIN));
        assertTrue(SchoolTimetablePolicy.acceptsResult(2,2,SchoolTimetablePolicy.PERSONAL,100));
        assertFalse(SchoolTimetablePolicy.acceptsResult(1,2,SchoolTimetablePolicy.PERSONAL,100));
        assertFalse(SchoolTimetablePolicy.acceptsResult(2,2,SchoolTimetablePolicy.PERSONAL,0));
        assertFalse(SchoolTimetablePolicy.acceptsResult(2,2,SchoolTimetablePolicy.PERSONAL,SchoolTimetablePolicy.MAX_BYTES+1));
    }
}
