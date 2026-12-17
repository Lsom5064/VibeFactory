from __future__ import annotations

import hashlib
import difflib
import json
import math
import mimetypes
import re
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Optional

try:
    from .ui_catalog import (
        catalog_layout_metadata,
        fallback_display_name,
        fallback_layout_kind,
    )
except ImportError:
    from ui_catalog import (  # type: ignore[no-redef]
        catalog_layout_metadata,
        fallback_display_name,
        fallback_layout_kind,
    )


try:
    from .ui_preview_metadata import infer_preview_view_classes
except ImportError:
    from ui_preview_metadata import infer_preview_view_classes


REVISION_LABEL_PATTERN = re.compile(r"^rev_\d{4}$")
LAYOUT_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
LAYOUT_CONFIGURATION_PATTERN = re.compile(r"^layout(?:-[A-Za-z0-9]+)*$")
RESOURCE_DIRECTORY_PATTERN = re.compile(
    r"^(?:values|layout|drawable|mipmap|color|font)(?:-[A-Za-z0-9]+)*$"
)
RESOURCE_REFERENCE_PATTERN = re.compile(
    r"@(?P<framework>android:)?(?P<type>[A-Za-z_][A-Za-z0-9_]*)/"
    r"(?P<name>[A-Za-z0-9_.]+)"
)
UNSAFE_XML_PATTERN = re.compile(br"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
MAX_XML_BYTES = 2 * 1024 * 1024
MAX_BINARY_RESOURCE_BYTES = 8 * 1024 * 1024
MAX_RESOURCE_DISCOVERY_DEPTH = 8
MAX_CODEX_CONTEXT_BYTES = 16 * 1024 * 1024
ALLOWED_BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
ANDROID_NAMESPACE = "http://schemas.android.com/apk/res/android"
UI_ANNOTATION_NAMESPACE = "urn:vibefactory:ui-annotations"
UI_ANNOTATION_SCHEMA_VERSION = "3"
UI_ANNOTATION_ACTIONS = {"delete", "move", "behavior", "add"}
MAX_UI_ANNOTATIONS = 500
MAX_UI_ANNOTATION_IMAGES = 6
MAX_UI_ANNOTATION_REFERENCE_IMAGES = 5


class UiEditorInputError(ValueError):
    pass


class UiEditorSecurityError(ValueError):
    pass


class UiEditorXmlError(ValueError):
    pass


class UiEditorFileTooLargeError(ValueError):
    pass


@dataclass(frozen=True)
class RevisionSource:
    available: bool
    project_root: Optional[Path]
    reason: str = ""


def is_within(candidate: Path, root: Path) -> bool:
    try:
        candidate.relative_to(root)
        return True
    except ValueError:
        return False


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_android_xml(content: bytes, *, source_name: str) -> ElementTree.Element:
    if len(content) > MAX_XML_BYTES:
        raise UiEditorFileTooLargeError(f"XML exceeds {MAX_XML_BYTES} bytes")
    if UNSAFE_XML_PATTERN.search(content):
        raise UiEditorSecurityError("DTD and entity declarations are not allowed")
    try:
        return ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise UiEditorXmlError(f"invalid XML in {source_name}: {exc}") from exc


def resolve_revision_source(
    *,
    workspaces_root: Path,
    task: dict[str, Any],
    snapshot: dict[str, Any],
    revision_label: str,
) -> RevisionSource:
    if not REVISION_LABEL_PATTERN.fullmatch(revision_label):
        raise UiEditorInputError("invalid revision label")

    workspace_value = str(snapshot.get("workspace_path") or task.get("workspace_path") or "").strip()
    project_value = str(snapshot.get("project_path") or task.get("project_path") or "").strip()
    if not workspace_value or not project_value:
        return RevisionSource(False, None, "Revision source is not available.")

    root = workspaces_root.expanduser().resolve()
    workspace = Path(workspace_value).expanduser().resolve()
    project = Path(project_value).expanduser().resolve()
    if not is_within(workspace, root) or not is_within(project, workspace):
        return RevisionSource(False, None, "Revision source is outside the server workspace.")
    if not workspace.is_dir() or not project.is_dir():
        return RevisionSource(False, None, "Revision source has been archived or removed.")
    current_project = str(task.get("project_path") or "").strip()
    if (
        str(task.get("status") or "").strip().lower() in {"queued", "running"}
        and current_project
        and Path(current_project).expanduser().resolve() == project
    ):
        # A newly allocated revision already contains the previous layout while
        # Codex is still changing it. Only completed, stable sources are editable;
        # older revisions remain available while another revision is building.
        return RevisionSource(False, None, "이 버전은 생성 중입니다. 완료된 뒤 UI를 수정해 주세요.")
    return RevisionSource(True, project)


def safe_layout_path(project_root: Path, layout_name: str, configuration: str) -> Path:
    if not LAYOUT_NAME_PATTERN.fullmatch(layout_name):
        raise UiEditorInputError("invalid layout name")
    if not LAYOUT_CONFIGURATION_PATTERN.fullmatch(configuration):
        raise UiEditorInputError("invalid layout configuration")

    resource_root = (project_root / "app" / "src" / "main" / "res").resolve()
    candidate = (resource_root / configuration / f"{layout_name}.xml").resolve()
    if not is_within(candidate, resource_root):
        raise UiEditorSecurityError("layout path escapes the resource root")
    return candidate


def list_layout_documents(project_root: Path) -> list[dict[str, Any]]:
    resource_root = (project_root / "app" / "src" / "main" / "res").resolve()
    if not resource_root.is_dir():
        return []

    catalog_metadata = catalog_layout_metadata(project_root)
    layouts: list[dict[str, Any]] = []
    for configuration_dir in sorted(resource_root.glob("layout*"), key=lambda item: item.name):
        if not configuration_dir.is_dir() or not LAYOUT_CONFIGURATION_PATTERN.fullmatch(configuration_dir.name):
            continue
        resolved_configuration = configuration_dir.resolve()
        if not is_within(resolved_configuration, resource_root):
            continue
        for layout_path in sorted(configuration_dir.glob("*.xml"), key=lambda item: item.name):
            resolved_layout = layout_path.resolve()
            if not is_within(resolved_layout, resolved_configuration) or not resolved_layout.is_file():
                continue
            content = resolved_layout.read_bytes()
            root = parse_android_xml(content, source_name=layout_path.name)
            metadata = catalog_metadata.get((layout_path.stem, configuration_dir.name), {})
            layout_kind = str(metadata.get("layout_kind") or fallback_layout_kind(layout_path.stem))
            layouts.append(
                {
                    "layout_name": layout_path.stem,
                    "configuration": configuration_dir.name,
                    "display_name": str(
                        metadata.get("display_name")
                        or fallback_display_name(layout_path.stem, layout_kind)
                    ),
                    "layout_kind": layout_kind,
                    "guide_available": bool(metadata.get("guide_available")),
                    "guide_element_count": int(metadata.get("guide_element_count") or 0),
                    "resource_path": f"res/{configuration_dir.name}/{layout_path.name}",
                    "root_tag": local_name(root.tag),
                    "sha256": sha256_bytes(content),
                    "size_bytes": len(content),
                }
            )
    return layouts


def extract_resource_references(xml_fragments: Iterable[bytes]) -> set[tuple[str, str]]:
    references: set[tuple[str, str]] = set()
    for fragment in xml_fragments:
        text = fragment.decode("utf-8", errors="replace")
        for match in RESOURCE_REFERENCE_PATTERN.finditer(text):
            if match.group("framework"):
                continue
            references.add((match.group("type"), match.group("name")))
    return references


def resource_definition(child: ElementTree.Element) -> Optional[tuple[str, str]]:
    name = str(child.attrib.get("name") or "").strip()
    if not name:
        return None
    resource_type = local_name(child.tag)
    if resource_type == "item":
        resource_type = str(child.attrib.get("type") or "").strip()
    if not resource_type:
        return None
    return resource_type, name


def resource_file_payload(path: Path, resource_root: Path) -> dict[str, Any]:
    resolved_path = path.resolve()
    if not is_within(resolved_path, resource_root) or not resolved_path.is_file():
        raise UiEditorSecurityError("resource path escapes the resource root")
    content = resolved_path.read_bytes()
    is_xml = resolved_path.suffix.lower() == ".xml"
    size_limit = MAX_XML_BYTES if is_xml else MAX_BINARY_RESOURCE_BYTES
    if len(content) > size_limit:
        raise UiEditorFileTooLargeError(f"resource exceeds {size_limit} bytes")
    if is_xml:
        parse_android_xml(content, source_name=resolved_path.name)
    relative_path = resolved_path.relative_to(resource_root).as_posix()
    media_type = "application/xml" if is_xml else (mimetypes.guess_type(resolved_path.name)[0] or "application/octet-stream")
    payload: dict[str, Any] = {
        "resource_path": f"res/{relative_path}",
        "kind": "xml" if is_xml else "binary",
        "media_type": media_type,
        "sha256": sha256_bytes(content),
        "size_bytes": len(content),
    }
    if is_xml:
        payload["content"] = content.decode("utf-8")
    return payload


def discover_resource_files(
    project_root: Path,
    initial_references: set[tuple[str, str]],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    resource_root = (project_root / "app" / "src" / "main" / "res").resolve()
    if not resource_root.is_dir():
        return [], [
            {"type": resource_type, "name": name}
            for resource_type, name in sorted(initial_references)
        ]

    pending = set(initial_references)
    processed: set[tuple[str, str]] = set()
    found_files: dict[str, dict[str, Any]] = {}
    resolved_references: set[tuple[str, str]] = set()

    for _ in range(MAX_RESOURCE_DISCOVERY_DEPTH):
        current = pending - processed
        if not current:
            break
        processed.update(current)
        nested_fragments: list[bytes] = []

        for values_dir in sorted(resource_root.glob("values*"), key=lambda item: item.name):
            if not values_dir.is_dir() or not RESOURCE_DIRECTORY_PATTERN.fullmatch(values_dir.name):
                continue
            for values_file in sorted(values_dir.glob("*.xml"), key=lambda item: item.name):
                content = values_file.read_bytes()
                root = parse_android_xml(content, source_name=values_file.name)
                matched_children = [
                    child
                    for child in list(root)
                    if resource_definition(child) in current
                ]
                if not matched_children:
                    continue
                payload = resource_file_payload(values_file, resource_root)
                found_files[payload["resource_path"]] = payload
                for child in matched_children:
                    definition = resource_definition(child)
                    if definition is not None:
                        resolved_references.add(definition)
                    nested_fragments.append(ElementTree.tostring(child, encoding="utf-8"))

        for resource_type, resource_name in current:
            for resource_dir in sorted(resource_root.glob(f"{resource_type}*"), key=lambda item: item.name):
                if not resource_dir.is_dir() or not RESOURCE_DIRECTORY_PATTERN.fullmatch(resource_dir.name):
                    continue
                for candidate in sorted(resource_dir.glob(f"{resource_name}.*"), key=lambda item: item.name):
                    if candidate.suffix.lower() != ".xml" and candidate.suffix.lower() not in ALLOWED_BINARY_SUFFIXES:
                        continue
                    payload = resource_file_payload(candidate, resource_root)
                    found_files[payload["resource_path"]] = payload
                    resolved_references.add((resource_type, resource_name))
                    if candidate.suffix.lower() == ".xml":
                        nested_fragments.append(candidate.read_bytes())

        pending.update(extract_resource_references(nested_fragments))

    unresolved = [
        {"type": resource_type, "name": name}
        for resource_type, name in sorted(processed - resolved_references)
    ]
    return [found_files[key] for key in sorted(found_files)], unresolved


def infer_layout_preview_hints(
    project_root: Path,
    layout_xml: bytes,
) -> dict[str, Any]:
    root = parse_android_xml(layout_xml, source_name="preview-layout.xml")
    android_id_key = f"{{{ANDROID_NAMESPACE}}}id"
    layout_ids = {
        value.rsplit("/", 1)[-1]
        for element in root.iter()
        if (value := str(element.attrib.get(android_id_key) or ""))
    }
    preview_children: dict[tuple[str, str], dict[str, Any]] = {}
    dynamic_text_ids: set[str] = set()
    conditional_empty_ids: set[str] = set()
    preview_sources: list[str] = []
    source_root = (project_root / "app" / "src" / "main").resolve()
    if not source_root.is_dir() or not is_within(source_root, project_root.resolve()):
        return {
            "preview_children": [],
            "preview_dynamic_text_view_ids": [],
            "preview_hidden_view_ids": [],
            "preview_view_classes": {},
        }

    inflate_pattern = re.compile(
        r"layoutInflater\s*\.\s*inflate\(\s*R\.layout\.([A-Za-z0-9_]+)\s*,\s*binding\.([A-Za-z0-9_]+)\s*,\s*false",
        re.MULTILINE,
    )
    text_pattern = re.compile(r"binding\.([A-Za-z0-9_]+)\.text\s*=", re.MULTILINE)
    empty_visibility_pattern = re.compile(
        r"binding\.([A-Za-z0-9_]+)\.visibility\s*=\s*if\s*\([^\n]*?\.isEmpty\(\)[^\n]*?\)\s*View\.VISIBLE\s*else\s*View\.GONE",
        re.MULTILINE,
    )
    for source_file in sorted(source_root.rglob("*")):
        if not source_file.is_file() or source_file.is_symlink() or source_file.suffix.lower() not in {".kt", ".java"}:
            continue
        if source_file.stat().st_size > 2 * 1024 * 1024:
            continue
        source = source_file.read_text(encoding="utf-8", errors="replace")
        preview_sources.append(source)
        for item_layout, container_id in inflate_pattern.findall(source):
            if container_id not in layout_ids:
                continue
            item_path = project_root / "app" / "src" / "main" / "res" / "layout" / f"{item_layout}.xml"
            if item_path.is_file():
                preview_children[(container_id, item_layout)] = {
                    "container_id": container_id,
                    "layout_name": item_layout,
                    "sample_count": 1,
                }
        dynamic_text_ids.update(item for item in text_pattern.findall(source) if item in layout_ids)
        conditional_empty_ids.update(item for item in empty_visibility_pattern.findall(source) if item in layout_ids)

    return {
        "preview_view_classes": infer_preview_view_classes(preview_sources),
        "preview_children": list(preview_children.values()),
        "preview_dynamic_text_view_ids": sorted(dynamic_text_ids),
        "preview_hidden_view_ids": sorted(conditional_empty_ids) if preview_children else [],
    }


def load_layout_document(
    project_root: Path,
    *,
    layout_name: str,
    configuration: str,
) -> dict[str, Any]:
    layout_path = safe_layout_path(project_root, layout_name, configuration)
    if not layout_path.is_file():
        raise FileNotFoundError(layout_path.name)
    content = layout_path.read_bytes()
    root = parse_android_xml(content, source_name=layout_path.name)
    references = extract_resource_references([content])
    preview_hints = infer_layout_preview_hints(project_root, content)
    metadata = catalog_layout_metadata(project_root).get((layout_name, configuration), {})
    layout_kind = str(metadata.get("layout_kind") or fallback_layout_kind(layout_name))
    references.update(
        ("layout", str(item["layout_name"]))
        for item in preview_hints["preview_children"]
    )
    resources, unresolved = discover_resource_files(project_root, references)
    return {
        "layout_name": layout_name,
        "configuration": configuration,
        "display_name": str(
            metadata.get("display_name") or fallback_display_name(layout_name, layout_kind)
        ),
        "layout_kind": layout_kind,
        "guide_available": bool(metadata.get("guide_available")),
        "guide_element_count": int(metadata.get("guide_element_count") or 0),
        "resource_path": f"res/{configuration}/{layout_name}.xml",
        "root_tag": local_name(root.tag),
        "xml": content.decode("utf-8"),
        "sha256": sha256_bytes(content),
        "size_bytes": len(content),
        "resource_references": [
            {"type": resource_type, "name": name}
            for resource_type, name in sorted(references)
        ],
        "resource_files": resources,
        "unresolved_resources": unresolved,
        **preview_hints,
    }


def safe_resource_path(project_root: Path, resource_path: str) -> Path:
    pure_path = PurePosixPath(resource_path)
    parts = pure_path.parts
    if pure_path.is_absolute() or ".." in parts or len(parts) != 3 or parts[0] != "res":
        raise UiEditorInputError("invalid resource path")
    if not RESOURCE_DIRECTORY_PATTERN.fullmatch(parts[1]):
        raise UiEditorInputError("resource directory is not allowed")
    suffix = Path(parts[2]).suffix.lower()
    if suffix != ".xml" and suffix not in ALLOWED_BINARY_SUFFIXES:
        raise UiEditorInputError("resource type is not allowed")

    resource_root = (project_root / "app" / "src" / "main" / "res").resolve()
    candidate = (resource_root / parts[1] / parts[2]).resolve()
    if not is_within(candidate, resource_root):
        raise UiEditorSecurityError("resource path escapes the resource root")
    return candidate


def load_resource_bytes(project_root: Path, resource_path: str) -> tuple[bytes, str]:
    candidate = safe_resource_path(project_root, resource_path)
    if not candidate.is_file():
        raise FileNotFoundError(candidate.name)
    content = candidate.read_bytes()
    is_xml = candidate.suffix.lower() == ".xml"
    size_limit = MAX_XML_BYTES if is_xml else MAX_BINARY_RESOURCE_BYTES
    if len(content) > size_limit:
        raise UiEditorFileTooLargeError(f"resource exceeds {size_limit} bytes")
    if is_xml:
        parse_android_xml(content, source_name=candidate.name)
    media_type = "application/xml" if is_xml else (mimetypes.guess_type(candidate.name)[0] or "application/octet-stream")
    return content, media_type


def validate_ui_draft_xml(xml_text: str, *, source_name: str) -> bytes:
    content = xml_text.encode("utf-8")
    parse_android_xml(content, source_name=source_name)
    return content


def validate_ui_annotation_xml(
    xml_text: str,
    *,
    task_id: str,
    revision_label: str,
    layout_name: str,
    configuration: str,
    base_xml_sha256: str,
) -> list[dict[str, Any]]:
    content = xml_text.encode("utf-8")
    root = parse_android_xml(content, source_name=f"{layout_name}.annotations.xml")
    expected_root = f"{{{UI_ANNOTATION_NAMESPACE}}}ui-annotations"
    if root.tag != expected_root or root.attrib.get("schemaVersion") not in {"1", "2", UI_ANNOTATION_SCHEMA_VERSION}:
        raise UiEditorInputError("unsupported UI annotation document")
    expected_metadata = {
        "taskId": task_id,
        "revisionLabel": revision_label,
        "layoutName": layout_name,
        "configuration": configuration,
        "baseXmlSha256": base_xml_sha256,
    }
    for key, expected in expected_metadata.items():
        if root.attrib.get(key) != expected:
            raise UiEditorInputError(f"UI annotation {key} does not match its revision")

    coordinate_space = None
    if any(key in root.attrib for key in ("referenceCanvasWidthDp", "referenceCanvasHeightDp", "previewCanvasHeightDp")):
        try:
            width_dp = float(root.attrib["referenceCanvasWidthDp"])
            height_dp = float(root.attrib["referenceCanvasHeightDp"])
            preview_height_dp = float(root.attrib.get("previewCanvasHeightDp", height_dp))
        except (KeyError, ValueError) as exc:
            raise UiEditorInputError("invalid UI annotation reference canvas") from exc
        if any(not math.isfinite(value) or not 1 <= value <= 100_000
               for value in (width_dp, height_dp, preview_height_dp)) or preview_height_dp < height_dp:
            raise UiEditorInputError("invalid UI annotation reference canvas")
        coordinate_space = {
            "reference_canvas_dp": {"width": width_dp, "height": height_dp},
            "preview_canvas_dp": {"width": width_dp, "height": preview_height_dp},
        }

    annotation_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}annotation"
    target_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}target"
    destination_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}destination"
    point_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}destination-point"
    instruction_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}instruction"
    image_ref_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}image-ref"
    addition_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}addition"
    sketch_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}sketch"
    image_layer_tag = f"{{{UI_ANNOTATION_NAMESPACE}}}image-layer"
    version = root.attrib["schemaVersion"]
    parsed: list[dict[str, Any]] = []
    annotation_ids: set[str] = set()
    children = list(root)
    if len(children) > MAX_UI_ANNOTATIONS:
        raise UiEditorFileTooLargeError(f"UI annotations exceed {MAX_UI_ANNOTATIONS} entries")
    for annotation in children:
        if annotation.tag != annotation_tag:
            raise UiEditorInputError("unexpected element in UI annotation document")
        annotation_id = str(annotation.attrib.get("id") or "")
        action = str(annotation.attrib.get("action") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", annotation_id) or annotation_id in annotation_ids:
            raise UiEditorInputError("invalid or duplicate UI annotation ID")
        if action not in UI_ANNOTATION_ACTIONS:
            raise UiEditorInputError("invalid UI annotation action")
        annotation_ids.add(annotation_id)
        targets = [child for child in annotation if child.tag == target_tag]
        destinations = [child for child in annotation if child.tag == destination_tag]
        points = [child for child in annotation if child.tag == point_tag]
        instructions = [child for child in annotation if child.tag == instruction_tag]
        image_refs = [child for child in annotation if child.tag == image_ref_tag]
        additions = [child for child in annotation if child.tag == addition_tag]
        sketches = [child for child in annotation if child.tag == sketch_tag]
        image_layer_elements = [child for child in annotation if child.tag == image_layer_tag]
        if len(targets) != 1 or len(destinations) > 1 or len(points) > 1 or len(instructions) != 1:
            raise UiEditorInputError("invalid UI annotation structure")
        if len(image_refs) > (MAX_UI_ANNOTATION_REFERENCE_IMAGES if version == "1" else MAX_UI_ANNOTATION_IMAGES):
            raise UiEditorFileTooLargeError(
                f"UI annotation images exceed {MAX_UI_ANNOTATION_IMAGES} entries"
            )
        image_ids = [str(image.attrib.get("id") or "") for image in image_refs]
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", image_id) for image_id in image_ids):
            raise UiEditorInputError("invalid UI annotation image reference")
        if len(set(image_ids)) != len(image_ids):
            raise UiEditorInputError("duplicate UI annotation image reference")
        image_roles = {image.attrib["id"]: image.attrib.get("role", "reference") for image in image_refs}
        if version in {"2", "3"}:
            if any(role not in {"reference", "sketch"} for role in image_roles.values()):
                raise UiEditorInputError("invalid annotation image role")
            if list(image_roles.values()).count("reference") > MAX_UI_ANNOTATION_REFERENCE_IMAGES or list(image_roles.values()).count("sketch") > 1:
                raise UiEditorFileTooLargeError("at most five reference images and one sketch are allowed")
        elif any("role" in image.attrib for image in image_refs):
            raise UiEditorInputError("annotation image roles require schema version 2")
        allowed_children = {target_tag, destination_tag, point_tag, instruction_tag, image_ref_tag, addition_tag}
        if version in {"2", "3"}:
            allowed_children.add(sketch_tag)
        if version == "3":
            allowed_children.add(image_layer_tag)
        if any(child.tag not in allowed_children for child in annotation):
            raise UiEditorInputError("unexpected UI annotation child")
        if action == "move" and not destinations and not points:
            raise UiEditorInputError("move annotation requires a destination")
        if action != "move" and (destinations or points):
            raise UiEditorInputError("only move annotations may include a destination")
        instruction = instructions[0].text or ""
        if len(instruction.encode("utf-8")) > 16 * 1024:
            raise UiEditorFileTooLargeError("UI annotation instruction is too large")
        if (action == "behavior" or (version in {"2", "3"} and action == "add")) and not instruction.strip():
            raise UiEditorInputError(f"{action} annotation requires an instruction")
        if len(sketches) > 1 or (sketches and (action != "behavior" or version not in {"2", "3"})):
            raise UiEditorInputError("only version 2 or 3 behavior annotations may include a modification sketch")
        if (action == "add" and len(additions) != 1) or (action != "add" and additions):
            raise UiEditorInputError("only add annotations require an addition region")

        image_layers: list[dict[str, Any]] = []
        if len(image_layer_elements) > MAX_UI_ANNOTATION_REFERENCE_IMAGES:
            raise UiEditorFileTooLargeError("at most five canvas images are allowed")
        if image_layer_elements and (action not in {"behavior", "add"} or not (additions or sketches)):
            raise UiEditorInputError("canvas images require a visual sketch region")
        for layer in image_layer_elements:
            image_id = str(layer.attrib.get("imageId") or "")
            if image_roles.get(image_id) != "reference" or any(item["image_id"] == image_id for item in image_layers):
                raise UiEditorInputError("canvas image must reference one unique attached image")
            if list(layer):
                raise UiEditorInputError("unexpected canvas image child")
            try:
                bounds = {key: float(layer.attrib[key]) for key in ("left", "top", "right", "bottom")}
            except (KeyError, ValueError) as exc:
                raise UiEditorInputError("invalid canvas image bounds") from exc
            if any(not math.isfinite(value) or not 0 <= value <= 1 for value in bounds.values()):
                raise UiEditorInputError("canvas image is outside the sketch region")
            if bounds["left"] >= bounds["right"] or bounds["top"] >= bounds["bottom"]:
                raise UiEditorInputError("canvas image must have positive size")
            image_layers.append({"image_id": image_id, "bounds": bounds})

        def target_payload(element: ElementTree.Element) -> dict[str, Any]:
            fields = {
                key: str(element.attrib.get(key) or "")
                for key in (
                    "stableId", "resourceId", "hierarchyPath", "className", "text",
                    "contentDescription", "previousSibling", "nextSibling",
                )
            }
            if not fields["stableId"] or len(fields["stableId"]) > 500:
                raise UiEditorInputError("invalid UI annotation target")
            coordinates: dict[str, float] = {}
            for key in ("left", "top", "right", "bottom"):
                try:
                    value = float(element.attrib[key])
                except (KeyError, ValueError) as exc:
                    raise UiEditorInputError("invalid UI annotation bounds") from exc
                if not 0.0 <= value <= 1.0:
                    raise UiEditorInputError("UI annotation bounds are outside the screen")
                coordinates[key] = value
            if coordinates["right"] < coordinates["left"] or coordinates["bottom"] < coordinates["top"]:
                raise UiEditorInputError("invalid UI annotation bounds")
            return {**fields, "bounds": coordinates}

        addition_payload: Optional[dict[str, Any]] = None
        sketch_payload: Optional[dict[str, Any]] = None
        if additions or sketches:
            addition = (additions or sketches)[0]
            is_modification = bool(sketches)

            def unit_value(element: ElementTree.Element, key: str) -> float:
                try:
                    value = float(element.attrib[key])
                except (KeyError, ValueError) as exc:
                    raise UiEditorInputError("invalid addition coordinate") from exc
                if not 0.0 <= value <= 1.0:
                    raise UiEditorInputError("addition coordinate is outside the region")
                return value

            def sketch_color(element: ElementTree.Element, key: str) -> str:
                value = element.attrib.get(key, "")
                if not re.fullmatch(r"#[0-9A-Fa-f]{8}", value):
                    raise UiEditorInputError("invalid addition color")
                return value.upper()

            bounds = (target_payload(targets[0])["bounds"] if is_modification else
                      {key: unit_value(addition, key) for key in ("left", "top", "right", "bottom")})
            if bounds["left"] >= bounds["right"] or bounds["top"] >= bounds["bottom"]:
                raise UiEditorInputError("addition region must have positive size")
            strokes: list[dict[str, Any]] = []
            replace_targets: list[dict[str, Any]] = []
            point_count = 0
            for child in addition:
                if child.tag == f"{{{UI_ANNOTATION_NAMESPACE}}}replace-target":
                    if is_modification:
                        raise UiEditorInputError("modification sketches cannot replace other targets")
                    replace_targets.append(target_payload(child))
                    if len(replace_targets) > 100:
                        raise UiEditorFileTooLargeError("too many replacement targets")
                elif child.tag == f"{{{UI_ANNOTATION_NAMESPACE}}}stroke":
                    if len(strokes) >= 256:
                        raise UiEditorFileTooLargeError("too many sketch strokes")
                    width = unit_value(child, "width")
                    if not 0.0 < width <= 0.08:
                        raise UiEditorInputError("invalid sketch stroke width")
                    stroke_points = []
                    for point in child:
                        if point.tag != f"{{{UI_ANNOTATION_NAMESPACE}}}point":
                            raise UiEditorInputError("unexpected sketch element")
                        stroke_points.append({key: unit_value(point, key) for key in ("x", "y")})
                        point_count += 1
                        if point_count > 8192:
                            raise UiEditorFileTooLargeError("too many sketch points")
                    if not stroke_points:
                        raise UiEditorInputError("sketch stroke requires points")
                    strokes.append({"color": sketch_color(child, "color"), "width": width, "points": stroke_points})
                else:
                    raise UiEditorInputError("unexpected addition element")
            if len({target["stableId"] for target in replace_targets}) != len(replace_targets):
                raise UiEditorInputError("duplicate replacement target")
            if not instruction.strip() and not strokes:
                raise UiEditorInputError("add annotation requires a sketch or an instruction")
            addition_payload = {
                "bounds": bounds, "background_color": sketch_color(addition, "backgroundColor"),
                "strokes": strokes, "replace_targets": replace_targets,
            }
            if is_modification:
                sketch_payload = {"bounds": bounds, "background_color": sketch_color(addition, "backgroundColor"),
                                  "strokes": strokes, "background_mode": "original"}
                addition_payload = None
            if not is_modification and ("canvasWidthDp" in addition.attrib or "canvasHeightDp" in addition.attrib):
                try:
                    canvas_dp = {key: float(addition.attrib[attr]) for key, attr in
                                 (("width", "canvasWidthDp"), ("height", "canvasHeightDp"))}
                except (KeyError, ValueError) as exc:
                    raise UiEditorInputError("invalid addition reference canvas size") from exc
                if any(not math.isfinite(value) or not 0 < value <= 100000 for value in canvas_dp.values()):
                    raise UiEditorInputError("invalid addition reference canvas size")
                addition_payload["reference_canvas_dp"] = canvas_dp
                addition_payload["region_dp"] = {
                    "left": bounds["left"] * canvas_dp["width"],
                    "top": bounds["top"] * canvas_dp["height"],
                    "width": (bounds["right"] - bounds["left"]) * canvas_dp["width"],
                    "height": (bounds["bottom"] - bounds["top"]) * canvas_dp["height"],
                }

        if "sketch" in image_roles.values() and not ((addition_payload or sketch_payload or {}).get("strokes") or image_layers):
            raise UiEditorInputError("sketch image requires matching strokes or canvas images")

        destination_point: Optional[dict[str, float]] = None
        destination_layout = None
        if points:
            try:
                destination_point = {key: float(points[0].attrib[key]) for key in ("x", "y")}
            except (KeyError, ValueError) as exc:
                raise UiEditorInputError("invalid UI annotation destination") from exc
            if any(not 0.0 <= value <= 1.0 for value in destination_point.values()):
                raise UiEditorInputError("UI annotation destination is outside the screen")
            attributes = points[0].attrib
            if any(key in attributes for key in ("anchorX", "anchorY")):
                try:
                    anchor = [float(attributes[key]) for key in ("anchorX", "anchorY")]
                except (KeyError, ValueError) as exc:
                    raise UiEditorInputError("invalid move insertion anchor") from exc
                if any(not 0 <= value <= 1 for value in anchor):
                    raise UiEditorInputError("invalid move insertion anchor")
            if "width" in attributes or "layout" in attributes:
                try:
                    move_width = float(attributes["width"])
                except (KeyError, ValueError) as exc:
                    raise UiEditorInputError("invalid move destination width") from exc
                mode = attributes.get("layout", "free")
                if not 0 < move_width <= 1 or mode not in {"free", "equal_width_row"}:
                    raise UiEditorInputError("invalid move destination layout")
                destination_layout = {"mode": mode, "width_fraction": move_width}
                if coordinate_space is not None:
                    destination_layout["width_dp"] = move_width * width_dp
        parsed.append(
            {
                "annotation_id": annotation_id,
                "action": action,
                "created_at": str(annotation.attrib.get("createdAt") or ""),
                "target": target_payload(targets[0]),
                "destination": target_payload(destinations[0]) if destinations else None,
                "destination_point": destination_point,
                **({"destination_layout": destination_layout} if destination_layout is not None else {}),
                "instruction": instruction,
                "image_ids": image_ids,
                "image_roles": image_roles,
                **({"image_layers": image_layers} if image_layers else {}),
                **({"coordinate_space": coordinate_space} if coordinate_space is not None else {}),
                **({"destination_center_dp": {"x": destination_point["x"] * width_dp,
                                              "y": destination_point["y"] * height_dp}}
                   if coordinate_space is not None and destination_point is not None else {}),
                **({"addition": addition_payload} if addition_payload is not None else {}),
                **({"sketch": sketch_payload} if sketch_payload is not None else {}),
            }
        )
    return parsed


def linked_ui_annotation_images(
    annotations: list[dict[str, Any]],
    images: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    image_by_id = {str(image.get("image_id") or ""): image for image in images}
    linked: list[dict[str, Any]] = []
    for annotation in annotations:
        annotation_id = str(annotation.get("annotation_id") or "")
        for image_id in annotation.get("image_ids") or []:
            image = image_by_id.get(str(image_id))
            if image is None:
                raise UiEditorInputError("referenced UI annotation image is missing")
            if str(image.get("element_stable_id") or "") != annotation_id:
                raise UiEditorInputError("UI annotation image belongs to a different change marker")
            linked.append({**image, "annotation_id": annotation_id,
                           "image_role": (annotation.get("image_roles") or {}).get(str(image_id), "reference")})
    return linked


def _element_identity(element: ElementTree.Element, path: str) -> str:
    android_id = element.attrib.get(f"{{{ANDROID_NAMESPACE}}}id", "")
    resource_name = android_id.rsplit("/", 1)[-1] if "/" in android_id else ""
    return f"id:{resource_name}" if resource_name else f"path:{path}"


def _flatten_elements(root: ElementTree.Element) -> dict[str, dict[str, Any]]:
    flattened: dict[str, dict[str, Any]] = {}

    def visit(element: ElementTree.Element, path: str) -> None:
        identity = _element_identity(element, path)
        flattened[identity] = {
            "tag": element.tag,
            "attributes": dict(sorted(element.attrib.items())),
            "text": (element.text or "").strip(),
            "path": path,
        }
        child_indexes: dict[str, int] = {}
        for child in list(element):
            tag = local_name(child.tag)
            child_index = child_indexes.get(tag, 0)
            child_indexes[tag] = child_index + 1
            visit(child, f"{path}/{tag}[{child_index}]")

    visit(root, f"/{local_name(root.tag)}[0]")
    return flattened


def structural_xml_diff(original_xml: str, edited_xml: str) -> dict[str, Any]:
    original_root = parse_android_xml(original_xml.encode("utf-8"), source_name="original.xml")
    edited_root = parse_android_xml(edited_xml.encode("utf-8"), source_name="edited.xml")
    original_nodes = _flatten_elements(original_root)
    edited_nodes = _flatten_elements(edited_root)
    changes: list[dict[str, Any]] = []

    for identity in sorted(original_nodes.keys() - edited_nodes.keys()):
        changes.append({"operation": "remove", "element": identity, "before": original_nodes[identity]})
    for identity in sorted(edited_nodes.keys() - original_nodes.keys()):
        changes.append({"operation": "add", "element": identity, "after": edited_nodes[identity]})
    for identity in sorted(original_nodes.keys() & edited_nodes.keys()):
        before = original_nodes[identity]
        after = edited_nodes[identity]
        if before == after:
            continue
        changed_fields = {
            field_name: {"before": before[field_name], "after": after[field_name]}
            for field_name in ("tag", "attributes", "text", "path")
            if before[field_name] != after[field_name]
        }
        changes.append({"operation": "change", "element": identity, "fields": changed_fields})

    unified = "\n".join(
        difflib.unified_diff(
            original_xml.splitlines(),
            edited_xml.splitlines(),
            fromfile="before.xml",
            tofile="edited.xml",
            lineterm="",
        )
    )
    return {
        "changed": bool(changes),
        "operation_count": len(changes),
        "operations": changes,
        "unified_diff": unified,
    }


def collect_ui_editor_source_context(project_root: Path) -> list[dict[str, str]]:
    resolved_project = project_root.resolve()
    source_roots = (
        resolved_project / "app" / "src" / "main" / "java",
        resolved_project / "app" / "src" / "main" / "kotlin",
        resolved_project / "app" / "src" / "main" / "res",
    )
    files: list[Path] = []
    for source_root in source_roots:
        if not source_root.is_dir():
            continue
        for candidate in source_root.rglob("*"):
            if not candidate.is_file() or candidate.is_symlink():
                continue
            if candidate.suffix.lower() not in {".kt", ".java", ".xml"}:
                continue
            resolved = candidate.resolve()
            if is_within(resolved, resolved_project):
                files.append(resolved)

    context: list[dict[str, str]] = []
    total_bytes = 0
    for source_file in sorted(set(files), key=lambda path: path.relative_to(resolved_project).as_posix()):
        content = source_file.read_bytes()
        total_bytes += len(content)
        if total_bytes > MAX_CODEX_CONTEXT_BYTES:
            raise UiEditorFileTooLargeError(
                f"Kotlin and XML context exceeds {MAX_CODEX_CONTEXT_BYTES} bytes"
            )
        context.append(
            {
                "path": source_file.relative_to(resolved_project).as_posix(),
                "content": content.decode("utf-8", errors="strict"),
            }
        )
    return context


VISUAL_INTENT_RULES = """- 스케치는 사용자가 원하는 화면을 표현하는 시각적 명세다. 설명, 스케치 전체의 구조와 개별 표현, 기존 화면 문맥을 함께 보고 무엇을 구현하려는지 추론한다. 사용자가 표현 유형을 따로 선택하게 하거나 특정 키워드로 유형을 고정하지 않는다.
- 레이아웃, 버튼, 입력 요소, 배경, 장식, 아이콘, 그림 콘텐츠 등이 표현될 수 있으며 이 예시에 한정하지 않는다. 하나의 스케치 안에 여러 역할이 섞일 수도 있다. 모든 그림을 아이콘으로 변환하거나 전체 스케치를 단일 이미지·단일 View로 축소하지 않는다.
- 요소의 묶음·포함 관계, 정렬·순서·간격·상대 크기, 전경과 배경의 관계를 해석하고 각 역할에 맞는 Android Views/XML, 레이아웃 제약, 스타일·drawable 또는 필요한 커스텀 렌더링으로 구현한다. 상호작용 요소에는 요청한 실제 동작과 상태 처리를 연결한다. 획마다 별도 컨트롤을 만들거나 비상호작용 배경에 임의의 클릭 동작을 부여하지 않는다.
- 사용자 설명의 구조·모양·기능을 우선하고 스케치가 전달하는 시각적 관계와 의미 있는 형태·색을 반영한다. 도구가 자동으로 표시한 테두리·화살표·핸들·번호·가림용 배경과 사용자가 디자인으로 그린 배경·장식을 구분한다. 지정하지 않은 세부 스타일은 기존 화면과 어울리도록 정돈한다.
- 구현 의도를 나타내는 손그림은 흔들림이나 개별 점·곡선·획 경로를 SVG/VectorDrawable/Canvas로 기계적으로 추적하지 않는다. 배치와 의미를 이해한 뒤 적절한 UI로 구현하며, 표준 아이콘으로 해석되는 경우에만 그 의미에 맞는 아이콘을 선택한다.
- 기본 동작은 스케치의 의도를 해석해 완성된 UI 또는 그래픽으로 구현하는 것이다. 배경·삽화·장식처럼 그림이 최종 결과가 되는 요청도 스케치의 주제·구도·형태·색과 지정 영역을 바탕으로 다듬어진 그래픽을 새로 구성해 사용한다. 그림 콘텐츠를 모두 표준 UI나 아이콘으로 치환하지 않는다.
- '배경으로 써줘', '그림을 사용해줘'처럼 용도만 지정한 요청은 원본 손그림을 그대로 재사용하라는 허용이 아니다. 용도나 문맥만으로 원형 보존을 추정하지 않는다. 손그림을 확대·자르기·색상 변경하거나 획을 벡터로 옮기기만 하고 스케치를 완성했다고 간주하지 않는다.
- 사용자가 원본 그림 자체를 수정 없이 그대로 사용하라고 명시적으로 요청한 경우에만 원본 손그림을 재사용한다. 특정 단어의 포함 여부가 아니라 요청 전체에서 원본의 획·질감까지 유지하려는 명시적 의도를 확인한다. 배치·색·의미를 유지하라는 요청은 이 예외에 해당하지 않는다. 예외를 적용했다면 결과 설명에 근거가 된 사용자 요청을 기록한다.
- 원본 재사용 예외도 편집 도구의 테두리·핸들·번호나 의도하지 않은 기존 화면까지 복사하는 허용은 아니다. 요청한 그림만 분리된 콘텐츠로 사용한다. 캔버스에 별도로 첨부·배치한 image_layers의 원본 이미지 리소스 정책은 유지하되, 합성 스케치를 첨부 원본처럼 취급해 위 기본 원칙을 우회하지 않는다.
- 완료 전에 스케치와 설명을 다시 대조하여 전체 구성, 요소 간 관계, 배경·스타일, 의미 있는 형태 및 요청한 동작이 반영됐는지 검토한다. 원본 재사용을 명시하지 않은 그림 콘텐츠는 스케치를 해석해 완성한 결과인지 확인한다. 단순 복제나 미완성 그래픽을 완료했다고 보고하지 않는다."""

EQUAL_WIDTH_MOVE_RULES = """- 같은 행에 이미 배치된 이동 결과도 행의 구성원이다. 모든 이동의 최종 destination_point와 width_fraction/width_dp를 함께 읽어 점선 사이·점선과 기존 UI 사이의 최종 좌우 순서를 반영한다.
- equal_width_row에는 고정된 개수 제한이나 원래 컨트롤의 최소 너비를 적용해 줄바꿈하지 않는다. 기존 고정 너비·minWidth·과한 가로 padding/inset을 조정해 같은 행 전체를 균등 분할한다. 기능과 접근성 설명을 보존하고 텍스트·아이콘을 배정된 공간에 맞춘다."""

ADDITION_REFLOW_RULES = """- 추가 영역의 위치·폭·높이는 사용자가 정한 고정 영역이다. 기존 UI와 동일한 weight로 나누어 추가 영역 자체를 축소하거나 아래로 옮기지 않는다.
- 추가 영역과 행이 짧은 쪽 높이의 절반을 넘게 겹치면 중심이 그 행 밖에 있어도 좌우 배치를 검토한다. 세로로 긴 추가 영역 옆에 여러 행을 배치할 수 있다. 영역을 제외한 왼쪽·오른쪽 공간을 각각 계산하고, 각 공간의 기존 UI끼리는 원래 너비 비율과 순서를 유지해 재배치한다.
- 추가 영역의 지정 너비를 유지하고 기존 UI의 고정 너비·minWidth·가로 padding/inset을 조정해 남는 좌우 공간에 맞춘다. 간격도 필요하면 줄인다. 기존 최소 너비나 48dp를 이유로 무조건 아래로 내리지 않는다. 좌우에 실제로 배치할 공간이 없을 때만 다음 줄로 내린다.
- 행 사이 추가는 겹치는 기존 UI와 영향을 받는 아래 UI를 필요한 만큼 아래로 민다. 빈 공간의 추가로 겹치지 않는 UI까지 재배치하지 않는다. 명시된 교체 대상 외의 기존 UI와 기능은 보존한다.
- 추가 영역과 스케치 좌표의 기준 캔버스는 고정이다. 아래 UI가 밀려 화면이 길어져도 addition.bounds/region_dp를 새 화면 높이로 다시 환산하지 않는다."""


def describe_addition_regions(annotations: list[dict[str, Any]]) -> str:
    lines = []
    for index, annotation in enumerate(annotations, start=1):
        addition = annotation.get("addition") or {}
        region = addition.get("region_dp")
        if annotation.get("action") != "add" or not isinstance(region, dict):
            continue
        dimensions = ", ".join(f"{key}={region[key]:.1f}dp" for key in ("left", "top", "width", "height"))
        lines.append(f"- 추가 표시 {index}의 새 UI 묶음 외곽: {dimensions}. 원본 미리보기 기준이며 부모 전체 크기로 확대하지 않는다.")
    return "\n".join(lines)


def build_ui_editor_codex_prompt(
    *,
    task_id: str,
    base_revision_label: str,
    generated_revision_label: str,
    layout_name: str,
    configuration: str,
    original_xml: str,
    annotation_xml: str,
    annotations: list[dict[str, Any]],
    preview_workspace_path: str,
    package_name: str,
    app_name: str,
    source_context: list[dict[str, str]],
    images: Optional[list[dict[str, Any]]] = None,
) -> tuple[str, dict[str, Any]]:
    linked_images = list(images or [])
    source_sections = "\n\n".join(
        f"### `{entry['path']}`\n\n```{Path(entry['path']).suffix.lstrip('.')}\n{entry['content']}\n```"
        for entry in source_context
    )
    prompt = f"""
## 시각적 UI 변경 표시 Revision 요청

사용자는 실행 화면을 직접 편집하지 않고 원본 화면 위에 변경 의도를 표시했다. 원본 XML, 주석 전용 XML, 주석이 보이는 스크린샷을 함께 해석해 실제 프로젝트 코드를 수정한다.

### 고정 계약

- Task ID: `{task_id}`
- 기준 Revision: `{base_revision_label}`
- 작업 Revision: `{generated_revision_label}`
- 대상 layout: `app/src/main/res/{configuration}/{layout_name}.xml`
- 앱 이름: `{app_name}`
- package name: `{package_name}`
- 원본 XML은 사용자가 수정한 결과물이 아니다. 주석 전용 XML의 `delete`, `move`, `behavior`, `add` 표시와 사용자 설명을 변경 의도의 최우선 기준으로 사용한다.
- 대상은 View ID만으로 판단하지 않는다. `stableId`, `resourceId`, `hierarchyPath`, View class, 표시 텍스트, 정규화 좌표, 앞뒤 형제 정보를 함께 사용한다.
- `delete`는 대상을 제거하고 관련 Kotlin/Java 참조와 이벤트를 안전하게 정리한다.
- `move`의 `destination_point`는 사용자가 화살표 끝을 놓은 정확한 정규화 좌표이며 이동 위치의 최우선 기준이다.
- coordinate_space가 있으면 정규화 좌표의 기준은 reference_canvas_dp다. 주변 UI가 밀려나 전체 스크린샷 높이(preview_canvas_dp)가 커져도 기준 높이를 바꾸지 않는다. destination_center_dp는 같은 목적지의 dp 중심 좌표다.
- 이동 미리보기의 파란 실선 원본은 고정되어 있고, 파란 점선 영역은 이동 후 크기만큼 공간을 확보한 상태다. 최종 앱에서는 선택 대상을 목적지로 이동하고 원본을 중복 생성하지 않는다. 주변 UI와 기능을 보존하며 겹치지 않게 배치한다.
- `destination_layout.mode=equal_width_row`이면 같은 행의 기존 UI와 이동할 UI 모두 동일한 너비를 갖는다. 행의 padding과 간격을 제외한 공간을 균등 분할하고 Android horizontal LinearLayout의 layout_width=0dp, layout_weight=1 또는 동등한 제약으로 구현한다. width_fraction/width_dp는 표시된 이동 후 너비다. anchorX/anchorY는 삽입 순서를 정하는 원래 포인터 위치이며 최종 중심 좌표로 사용하지 않는다.
{EQUAL_WIDTH_MOVE_RULES}
- 이동 후 대상 View의 중심이 `destination_point`와 일치하도록 배치한다. `destination` View 정보는 주변 구조와 제약을 파악하기 위한 참고일 뿐이며, 그 View의 중심으로 좌표를 바꾸지 않는다.
- 절대 좌표에 고정하지 말고 ConstraintLayout 제약, 형제 순서, margin 등을 사용해 표시된 위치와 방향을 다양한 화면 크기에서도 최대한 유지한다.
- `behavior`는 기존 요소의 모양·기능 변경이다. 색·크기·글꼴·모양 등 스타일만 요청하면 기존 동작과 상태 처리를 보존하고, 기능 변경을 요청한 경우에만 해당 동작을 수정한다.
- behavior.sketch는 선택 요소의 원본 위에 덧그린 수정 의도다. 스케치 좌표는 선택 요소 내부의 0~1 좌표이며 화면 확대 배율과 무관하다. 원본 손그림의 재사용은 아래 공통 해석 정책의 명시적 요청 예외에만 따른다. 의도하지 않은 기존 화면 전체를 교체하지 않는다.
- image_role=sketch는 원본 배경·캔버스 이미지·펜 선을 합성한 편집 결과이고, image_role=reference는 개별 첨부 원본이다. 기본적으로 합성 결과 전체를 앱 이미지로 붙이지 않고, 원본 재사용을 명시한 경우에도 요청한 그림만 분리한다.
- image_layers는 사용자가 스케치 캔버스 안에 직접 배치한 이미지다. 각 bounds는 선택 요소/추가 영역 내부의 0~1 좌표이며 보기 확대와 무관하다. 목록 순서대로 이미지를 겹치고 그 위에 펜 선을 해석한다. 위치·크기·종횡비를 보존한다. 설명에서 참고용이라고 지정하지 않은 배치 이미지는 연결된 원본 파일을 실제 이미지 리소스로 사용한다. 그 외 첨부는 참고 자료로 해석한다.
- `add`는 초록색 추가 영역에 새 UI를 구현한다. target은 기존 부모·주변 구조를 찾는 기준이며, 추가 위치와 크기는 addition.bounds를 사용한다. 스케치의 좌표는 추가 영역 내부 기준이다.
- addition.region_dp가 있으면 해당 미리보기 기준 위치·폭·높이를 새 UI 묶음의 외곽으로 사용한다. 부모의 빈 공간 전체로 확대하지 않는다. 각 UI 요소의 상대 크기·순서·간격을 해석하고 최종 제약·margin을 이 영역에 맞춘다. 의도를 표현한 손그림의 개별 획을 그대로 복제하는 대신 요청한 구조·형태·스타일을 구현한다. 추가 영역의 외곽 위치·크기를 임의로 바꾸지 않는다.
- 추가 스케치와 설명을 실제 Android Views/XML, 완성된 그래픽 및 필요한 Kotlin 동작으로 구현한다. 원본 손그림의 재사용은 아래 공통 해석 정책의 명시적 요청 예외에만 따른다. 펜 색이나 가림용 배경색을 최종 디자인 색으로 강제하지 않는다.
{VISUAL_INTENT_RULES}
- addition.replace_targets가 비어 있으면 기존 UI와 기능을 유지하며 추가 공간을 마련한다. 배경색으로 덮인 것은 그리기용 표시이며 삭제 지시가 아니다. 교체 대상이 명시된 경우에만 해당 요소를 교체하고 관련 참조를 갱신한다.
{ADDITION_REFLOW_RULES}
- 사용자가 요구하지 않은 재디자인을 하지 않는다.
- 기준 Revision은 수정하지 않는다. 현재 `project` 디렉터리만 수정한다.
- 기존 View ID와 Kotlin 동작, package name, Task ID, 런타임 LLM·데이터 API·오류 보고 계약을 유지한다.
- 변경 구조가 다양한 Android 화면 크기, 회전, 키보드, 긴 텍스트에서 깨지지 않도록 constraint와 scroll 구조를 보정한다.
- 주석 스크린샷은 위치 확인용 근거이며 원본 화면의 픽셀을 앱 리소스로 복사하지 않는다.
- 주석이 모호하거나 서로 충돌하면 사용자 설명을 우선하고, 임의로 기능을 제거하지 않는다.
- 변경을 마치면 XML parse/resource linking, Kotlin compile, lint와 release APK build가 통과해야 한다.
- 결과와 제한을 `.codex_result/task_result.json`에 전문 기록한다.

{describe_addition_regions(annotations)}

### 변경 전 XML 전문

```xml
{original_xml}
```

### 주석 전용 XML 전문

```xml
{annotation_xml}
```

### 검증된 주석 데이터

```json
{json.dumps(annotations, ensure_ascii=False, indent=2)}
```

### 부연 설명에 첨부된 참고 이미지

각 항목의 `annotation_id`를 주석 데이터와 연결한다. `image_layers`에서 참조하는 이미지는 지정된 위치의 이미지 요소이며 해당 원본 파일을 사용한다. 배치되지 않은 첨부는 참고 자료다. 합성 스케치에는 공통 해석 정책을 적용하며, 원본 재사용을 명시한 경우에도 요청한 그림만 분리한다.

```json
{json.dumps(linked_images, ensure_ascii=False, indent=2)}
```

### 주석이 표시된 전체 화면 스크린샷

`{preview_workspace_path or '(없음)'}`

## 현재 Kotlin/Java/XML 소스 전문

{source_sections}
""".strip() + "\n"
    payload = {
        "task_id": task_id,
        "base_revision_label": base_revision_label,
        "generated_revision_label": generated_revision_label,
        "layout_name": layout_name,
        "configuration": configuration,
        "original_xml": original_xml,
        "annotation_xml": annotation_xml,
        "annotations": annotations,
        "images": linked_images,
        "preview_workspace_path": preview_workspace_path,
        "package_name": package_name,
        "app_name": app_name,
        "source_context": source_context,
        "prompt": prompt,
    }
    return prompt, payload


def build_ui_editor_chat_context(
    *,
    task_id: str,
    base_revision_label: str,
    generated_revision_label: str,
    user_prompt: str,
    drafts: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    draft_payloads: list[dict[str, Any]] = []
    sections: list[str] = []
    for index, draft in enumerate(drafts, start=1):
        original_xml = str(draft.get("original_xml") or "")
        annotation_xml = str(draft.get("annotation_xml") or "")
        annotations = draft.get("annotations")
        if not isinstance(annotations, list):
            annotations = []
        images = draft.get("images")
        if not isinstance(images, list):
            images = []
        sections.append(
            f"""### 저장된 UI 변경 표시 {index}: `app/src/main/res/{draft.get('configuration') or 'layout'}/{draft.get('layout_name') or ''}.xml`

{describe_addition_regions(annotations)}

#### 원본 XML 전문

```xml
{original_xml}
```

#### 주석 전용 XML 전문

```xml
{annotation_xml}
```

#### 검증된 변경 표시

```json
{json.dumps(annotations, ensure_ascii=False, indent=2)}
```

#### 부연 설명에 첨부된 참고 이미지

```json
{json.dumps(images, ensure_ascii=False, indent=2)}
```

#### 주석이 표시된 화면

`{draft.get('preview_workspace_path') or '(없음)'}`
"""
        )
        draft_payloads.append(
            {
                "draft_id": draft.get("draft_id") or "",
                "version": int(draft.get("version") or 0),
                "layout_name": draft.get("layout_name") or "",
                "configuration": draft.get("configuration") or "layout",
                "original_xml": original_xml,
                "annotation_xml": annotation_xml,
                "annotations": annotations,
                "images": images,
                "preview_workspace_path": draft.get("preview_workspace_path") or "",
                "confirmed_at": draft.get("confirmed_at") or "",
            }
        )

    prompt = f"""## 채팅 요청에 선택된 저장 UI

사용자가 아래 시각적 변경 표시를 현재 채팅 요청의 UI 기준으로 선택했다.

- Task ID: `{task_id}`
- 기준 Revision: `{base_revision_label}`
- 작업 Revision: `{generated_revision_label}`
- 최신 채팅 요청: {user_prompt.strip()}
- 원본 XML을 직접 편집한 결과로 취급하지 말고, 주석 XML과 스크린샷을 해석해 실제 앱 코드에 반영한다.
- delete는 빨강, move는 파랑, behavior(모양·기능 변경)는 보라, add는 초록 표시이며 대상 식별 정보와 사용자 설명을 모두 사용한다.
- behavior의 스타일 변경만 요청하면 기존 동작을 보존한다. 기능 변경 요청이면 명시한 동작을 구현한다. sketch는 선택 요소 원본 위의 표시이며 좌표는 요소 내부 0~1 기준이다. image_role로 스케치와 참고 이미지를 구분하고 둘 다 설명과 함께 참고한다.
- add의 target은 기존 부모·주변 UI이며 실제 추가 위치·크기는 addition.bounds다. 스케치 좌표는 추가 영역 내부 기준이다. 스케치와 설명을 실제 Views/XML, 완성된 그래픽 및 필요한 Kotlin 동작으로 구현한다. 원본 손그림의 재사용은 아래 공통 해석 정책의 명시적 요청 예외에만 따른다.
- addition.region_dp는 미리보기 기준 새 UI 묶음의 외곽 위치·폭·높이다. 부모의 빈 공간 전체로 확대하지 말고 해당 영역 안에 UI 요소의 상대 크기·순서·간격을 맞춘다. 의도를 표현한 손그림의 개별 획을 그대로 복제하는 대신 요청한 구조·형태·스타일을 구현한다. 추가 영역의 외곽 위치·크기를 보존하고 기존 부모 여백은 이 위치를 바꾸지 않는 범위에서 유지한다.
{VISUAL_INTENT_RULES}
- add의 배경색 덮기는 그리기용 표시다. addition.replace_targets가 비어 있으면 기존 요소를 유지하며 공간을 마련하고, 명시된 교체 대상만 교체한다. 스케치 펜·배경색을 최종 디자인에 강제하지 않는다.
{ADDITION_REFLOW_RULES}
- move의 `destination_point`는 사용자가 지정한 화살표 끝의 정확한 이동 위치다. 대상 View의 중심을 이 좌표에 맞추고, 함께 기록된 `destination` View의 중심으로 대체하지 않는다.
- destination_layout의 equal_width_row는 같은 행의 기존 UI와 이동할 UI 전체의 너비를 균등하게 나누라는 뜻이다. 저장된 destination_point는 균등 배치된 점선의 중심이며 width_fraction/width_dp도 함께 반영한다.
{EQUAL_WIDTH_MOVE_RULES}
- 이동 결과는 고정 픽셀 좌표 대신 제약, 형제 순서와 margin으로 표현해 화면 크기가 바뀌어도 사용자가 지정한 방향과 상대 위치를 유지한다.
- 최신 채팅 요청은 기능과 세부 동작을 설명하며, 명시적으로 충돌하는 경우 최신 채팅 요청을 우선한다.
- 기존 View ID, Kotlin 동작, package name, Task ID, 런타임 API와 오류 보고 계약을 유지한다.
- 삭제·이동·동작 변경·추가에 맞춰 XML, Kotlin/Java 참조와 이벤트 처리를 함께 수정한다. 추가된 화면 요소를 사용설명서 카탈로그에도 반영한다.
- 이 섹션이 없는 후속 요청에서는 저장 UI 초안을 새 입력으로 간주하지 않는다.

{chr(10).join(sections)}
""".strip() + "\n"
    payload = {
        "task_id": task_id,
        "base_revision_label": base_revision_label,
        "generated_revision_label": generated_revision_label,
        "user_prompt": user_prompt,
        "drafts": draft_payloads,
        "prompt": prompt,
    }
    return prompt, payload
