import unittest
import tempfile
from pathlib import Path
from server.ui_preview_metadata import infer_preview_view_classes
from server.ui_editor_server import infer_layout_preview_hints
from server.ui_preview_policy import XML_UI_PREVIEW_POLICY
from server.server import render_task_agents_md, render_prompt_md, load_settings

class UiPreviewMetadataTests(unittest.TestCase):
    def test_custom_kotlin_and_java_container_inheritance(self):
        result=infer_preview_view_classes([
            'package sample\nimport android.widget.ScrollView\nopen class Panel(ctx: Context, attrs: AttributeSet? = null) : ScrollView(ctx, attrs) {}\nclass Derived(ctx: Context): Panel(ctx) {}',
            'package other; import android.widget.LinearLayout; public class Holder extends LinearLayout { }',
        ])
        self.assertEqual('ScrollView',result['sample.Panel'])
        self.assertEqual('ScrollView',result['sample.Derived'])
        self.assertEqual('LinearLayout',result['other.Holder'])
    def test_import_aliases_collisions_cycles_and_fake_declarations(self):
        result=infer_preview_view_classes([
            'package a\nimport androidx.core.widget.NestedScrollView as Scroller\nclass Panel(ctx: Context): Scroller(ctx) {}\nclass A: B(){}\nclass B: A(){}',
            'package b\nclass Panel: android.widget.FrameLayout() {}\nval text = "class Fake: ScrollView() {}"\n// class Missing: LinearLayout() {}',
        ])
        self.assertEqual('NestedScrollView',result['a.Panel'])
        self.assertEqual('FrameLayout',result['b.Panel'])
        self.assertNotIn('a.A',result)
        self.assertNotIn('b.Fake',result)
        self.assertNotIn('b.Missing',result)
    def test_source_hints_do_not_modify_canonical_xml(self):
        with tempfile.TemporaryDirectory() as temporary:
            project=Path(temporary)
            source=project/'app/src/main/kotlin/sample/Panel.kt';source.parent.mkdir(parents=True)
            source.write_text('package sample\nclass Panel(ctx: Context): android.widget.ScrollView(ctx) {}')
            xml=b'<sample.Panel xmlns:android="http://schemas.android.com/apk/res/android" android:id="@+id/panel" />'
            before=bytes(xml)
            hints=infer_layout_preview_hints(project,xml)
            self.assertEqual({'sample.Panel':'ScrollView'},hints['preview_view_classes'])
            self.assertEqual(before,xml)
    def test_generation_and_task_contract_both_include_editability_without_losing_functionality(self):
        task={'task_id':'preview-policy-test','user_id':'test-user','device_id':'test-device','prompt':'실시간 결과를 보여주는 앱'}
        for instructions in [render_task_agents_md(task['task_id']),render_prompt_md(task,load_settings())]:
            self.assertIn(XML_UI_PREVIEW_POLICY,instructions)
            self.assertIn('tools:visibility="visible"',instructions)
            self.assertIn('tools:listitem=',instructions)
            self.assertIn('가짜 데이터로 대체하지 않는다',instructions)

if __name__ == '__main__': unittest.main()
