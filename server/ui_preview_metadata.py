"""Conservative source hints: resolve custom View parents without executing app code."""
from __future__ import annotations
import re

PREVIEW_BASES = {
    'View', 'LinearLayout', 'FrameLayout', 'RelativeLayout', 'ConstraintLayout',
    'ScrollView', 'NestedScrollView', 'HorizontalScrollView', 'TableLayout', 'TableRow',
    'GridLayout', 'TextView', 'Button', 'EditText', 'ImageView', 'ImageButton', 'CheckBox',
    'Switch', 'SwitchCompat', 'RadioButton', 'RadioGroup', 'ProgressBar', 'SeekBar',
    'RatingBar', 'Space', 'RecyclerView', 'CardView', 'MaterialCardView',
    'MaterialButton', 'MaterialTextView', 'TextInputEditText', 'TextInputLayout',
    'AppCompatTextView', 'AppCompatButton', 'AppCompatEditText', 'AppCompatImageView',
    'AppCompatImageButton', 'AppCompatCheckBox', 'AppCompatRadioButton',
}

def infer_preview_view_classes(sources: list[str]) -> dict[str, str]:
    declarations: dict[str, str] = {}
    for raw in sources:
        # Comments and strings are never evidence of a class declaration.
        source = re.sub(r'"""[\s\S]*?"""|"(?:\\.|[^"\\])*"|/\*[\s\S]*?\*/|//[^\n]*', ' ', raw)
        package_match = re.search(r'\bpackage\s+([\w.]+)', source)
        package = package_match.group(1) if package_match else ''
        imports = {alias or name.rsplit('.', 1)[-1]: name for name, alias in
                   re.findall(r'\bimport\s+([\w.]+)(?:\s+as\s+(\w+))?', source)}
        for match in re.finditer(r'\bclass\s+([A-Za-z_]\w*)([^{};]{0,4000})', source):
            name, header = match.groups()
            java = re.search(r'\bextends\s+([\w.]+)', header)
            parent = java.group(1) if java else ''
            if not parent:
                depth = 0
                for index, char in enumerate(header):
                    if char in '(<[': depth += 1
                    elif char in ')>]': depth = max(0, depth - 1)
                    elif char == ':' and depth == 0:
                        base = re.match(r'\s*([\w.]+)', header[index + 1:])
                        parent = base.group(1) if base else ''
                        break
            if not parent: continue
            if '.' not in parent:
                parent = imports.get(parent, parent if parent in PREVIEW_BASES else f'{package}.{parent}'.strip('.'))
            declarations[f'{package}.{name}'.strip('.')] = parent
    result: dict[str, str] = {}
    for name in declarations:
        parent = declarations[name]
        visited = {name}
        while parent in declarations and parent not in visited:
            visited.add(parent)
            parent = declarations[parent]
        short = parent.rsplit('.', 1)[-1]
        if parent not in visited and short in PREVIEW_BASES:
            result[name] = short
    return result
