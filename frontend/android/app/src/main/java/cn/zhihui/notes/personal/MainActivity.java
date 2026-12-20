package cn.zhihui.notes.personal;

import com.getcapacitor.BridgeActivity;
import android.os.Bundle;

public class MainActivity extends BridgeActivity {
    @Override protected void onCreate(Bundle savedInstanceState) {
        registerPlugin(PersonalStorePlugin.class);
        registerPlugin(SchoolTimetablePlugin.class);
        super.onCreate(savedInstanceState);
    }
}
