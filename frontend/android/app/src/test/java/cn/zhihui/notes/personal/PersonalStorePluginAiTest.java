package cn.zhihui.notes.personal;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import java.io.IOException;
import java.net.SocketTimeoutException;
import org.junit.Test;

public class PersonalStorePluginAiTest {
    @Test
    public void flashcardRequestBudgetKeepsOtherToolsUnchanged() {
        assertEquals(800, PersonalStorePlugin.aiMaxTokens("flashcards"));
        assertEquals(1200, PersonalStorePlugin.aiMaxTokens("mindmap"));
        assertEquals(400, PersonalStorePlugin.aiMaxTokens("summary"));
        assertEquals(400, PersonalStorePlugin.aiMaxTokens("tags"));
    }

    @Test
    public void legacySavesMayOmitFlashcardsButMustContainNotes() {
        assertTrue(PersonalStorePlugin.mayOmitCollection("flashcards"));
        assertTrue(PersonalStorePlugin.mayOmitCollection("templates"));
        assertTrue(PersonalStorePlugin.mayOmitCollection("note_revisions"));
        assertFalse(PersonalStorePlugin.mayOmitCollection("notes"));
        assertFalse(PersonalStorePlugin.mayOmitCollection("drafts"));
    }

    @Test
    public void invalidResponseRetainsItsReason() {
        Exception error = new IllegalStateException("invalid_response");
        assertEquals("invalid_response", PersonalStorePlugin.aiFailureReason(error, 30));
        assertEquals("invalid_response", PersonalStorePlugin.aiFailureReason(error, 7600));
    }

    @Test
    public void authenticationTimeoutAndNetworkErrorsKeepTheirReasons() {
        assertEquals("auth_error", PersonalStorePlugin.aiFailureReason(new IllegalStateException("auth_error"), 30));
        assertEquals("timeout", PersonalStorePlugin.aiFailureReason(new SocketTimeoutException(), 30));
        assertEquals("timeout", PersonalStorePlugin.aiFailureReason(new IOException(), 7600));
        assertEquals("api_error", PersonalStorePlugin.aiFailureReason(new IOException(), 30));
    }
}
