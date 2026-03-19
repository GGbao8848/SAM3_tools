from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


def _expected_json_name(json_path: Path) -> str | None:
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    image_meta = payload.get("image") if isinstance(payload.get("image"), dict) else {}
    image_name = str(payload.get("imagePath") or image_meta.get("file_name") or "").strip()
    if not image_name:
        return None
    return Path(image_name).with_suffix(".json").name


def _replace_paths(node: Any, abs_map: dict[str, str], rel_map: dict[str, str]) -> Any:
    if isinstance(node, dict):
        return {k: _replace_paths(v, abs_map, rel_map) for k, v in node.items()}
    if isinstance(node, list):
        return [_replace_paths(v, abs_map, rel_map) for v in node]
    if isinstance(node, str):
        if node in abs_map:
            return abs_map[node]
        if node in rel_map:
            return rel_map[node]
    return node


def migrate_user_outputs(user_root: Path) -> dict[str, Any]:
    outputs_root = user_root / "outputs"
    history_path = user_root / "jobs" / "history.json"
    backup_path = history_path.with_name(f"history.json.bak_{datetime.now().strftime('%Y%m%d_%H%M%S')}")

    rename_map_abs: dict[str, str] = {}
    rename_map_rel: dict[str, str] = {}
    renamed: list[dict[str, Any]] = []
    conflicts: list[dict[str, str]] = []

    for output_dir in sorted(path for path in outputs_root.iterdir() if path.is_dir()):
        for json_path in sorted(output_dir.glob("*.json")):
            expected_json_name = _expected_json_name(json_path)
            if not expected_json_name or json_path.name == expected_json_name:
                continue

            target_json = output_dir / expected_json_name
            source_xml = json_path.with_suffix(".xml")
            target_xml = target_json.with_suffix(".xml")

            if target_json.exists() and target_json.resolve(strict=False) != json_path.resolve(strict=False):
                conflicts.append(
                    {
                        "type": "json_exists",
                        "source": str(json_path),
                        "target": str(target_json),
                    }
                )
                continue
            if source_xml.exists() and target_xml.exists() and target_xml.resolve(strict=False) != source_xml.resolve(strict=False):
                conflicts.append(
                    {
                        "type": "xml_exists",
                        "source": str(source_xml),
                        "target": str(target_xml),
                    }
                )
                continue

            old_json_abs = str(json_path.resolve(strict=False))
            old_json_rel = str(json_path.resolve(strict=False).relative_to(user_root)).replace("\\", "/")
            new_json_abs = str(target_json.resolve(strict=False))
            new_json_rel = str(target_json.resolve(strict=False).relative_to(user_root)).replace("\\", "/")
            rename_map_abs[old_json_abs] = new_json_abs
            rename_map_rel[old_json_rel] = new_json_rel
            json_path.rename(target_json)

            xml_renamed = False
            if source_xml.exists():
                old_xml_abs = str(source_xml.resolve(strict=False))
                old_xml_rel = str(source_xml.resolve(strict=False).relative_to(user_root)).replace("\\", "/")
                new_xml_abs = str(target_xml.resolve(strict=False))
                new_xml_rel = str(target_xml.resolve(strict=False).relative_to(user_root)).replace("\\", "/")
                rename_map_abs[old_xml_abs] = new_xml_abs
                rename_map_rel[old_xml_rel] = new_xml_rel
                source_xml.rename(target_xml)
                xml_renamed = True

            renamed.append(
                {
                    "output_dir": output_dir.name,
                    "old_json": old_json_rel,
                    "new_json": new_json_rel,
                    "xml_renamed": xml_renamed,
                }
            )

    history_updated = False
    if history_path.exists():
        shutil.copy2(history_path, backup_path)
        payload = json.loads(history_path.read_text(encoding="utf-8"))
        updated = _replace_paths(payload, rename_map_abs, rename_map_rel)
        history_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
        history_updated = True

    remaining = 0
    for output_dir in sorted(path for path in outputs_root.iterdir() if path.is_dir()):
        for json_path in sorted(output_dir.glob("*.json")):
            expected_json_name = _expected_json_name(json_path)
            if expected_json_name and json_path.name != expected_json_name:
                remaining += 1

    return {
        "renamed_count": len(renamed),
        "conflict_count": len(conflicts),
        "remaining_mismatch_count": remaining,
        "history_updated": history_updated,
        "history_backup": str(backup_path) if history_updated else "",
        "renamed": renamed,
        "conflicts": conflicts,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Migrate output annotation filenames to match image names.")
    parser.add_argument("user_root", help="Path to a user workspace root, e.g. workspaces/llq")
    args = parser.parse_args()

    summary = migrate_user_outputs(Path(args.user_root).resolve())
    print(json.dumps(summary, ensure_ascii=False, indent=2))
