"""Deterministic AST-based comparison of Python source snapshots.

The extractor reports structural changes only. It does not infer semantic
equivalence or decide whether documentation is stale.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any


def _location(node: ast.AST | None) -> int | None:
    return getattr(node, "lineno", None) if node is not None else None


def _dump(node: ast.AST) -> str:
    return ast.dump(node, annotate_fields=True, include_attributes=False)


def _value(node: ast.AST | None) -> Any:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return _dump(node)


def _target_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, (ast.Tuple, ast.List)):
        names: list[str] = []
        for item in node.elts:
            names.extend(_target_names(item))
        return names
    return []


def _argument_data(args: ast.arguments) -> dict[str, Any]:
    positional = list(args.posonlyargs) + list(args.args)
    defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
    result: dict[str, Any] = {}
    for arg, default in zip(positional, defaults):
        result[arg.arg] = {"kind": "positional", "default": _value(default)}
    if args.vararg:
        result[args.vararg.arg] = {"kind": "vararg", "default": None}
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        result[arg.arg] = {"kind": "keyword_only", "default": _value(default)}
    if args.kwarg:
        result[args.kwarg.arg] = {"kind": "kwarg", "default": None}
    return result


def _collect(source: str, path: str) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    tree = ast.parse(source, filename=path)
    symbols: dict[str, dict[str, Any]] = {}
    imports: list[dict[str, Any]] = []

    def visit_body(body: list[ast.stmt], prefix: str = "", module_level: bool = False) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = f"{prefix}.{node.name}" if prefix else node.name
                symbols[name] = {
                    "kind": "function",
                    "line": _location(node),
                    "args": _argument_data(node.args),
                    "returns": _value(node.returns),
                    "decorators": sorted(_value(item) or "" for item in node.decorator_list),
                    "signature": {
                        "args": _dump(node.args),
                        "returns": _dump(node.returns) if node.returns else None,
                    },
                    "body": _dump(ast.Module(body=node.body, type_ignores=[])),
                    "rename_eligible": not (
                        len(node.body) == 1 and isinstance(node.body[0], (ast.Pass, ast.Expr))
                        and (isinstance(node.body[0], ast.Pass) or isinstance(node.body[0].value, ast.Constant)
                             and node.body[0].value.value is Ellipsis)
                    ),
                }
                visit_body(node.body, name, False)
            elif isinstance(node, ast.ClassDef):
                name = f"{prefix}.{node.name}" if prefix else node.name
                symbols[name] = {
                    "kind": "class",
                    "line": _location(node),
                    "bases": [_value(item) for item in node.bases],
                    "keywords": {item.arg or "**": _value(item.value) for item in node.keywords},
                    "decorators": sorted(_value(item) or "" for item in node.decorator_list),
                    "body": _dump(ast.Module(body=node.body, type_ignores=[])),
                }
                visit_body(node.body, name, False)
            elif module_level and isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    for name in _target_names(target):
                        symbols[f"@module.{name}"] = {
                            "kind": "assignment",
                            "line": _location(node),
                            "value": _value(node.value),
                            "annotation": _value(node.annotation) if isinstance(node, ast.AnnAssign) else None,
                        }
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                imports.append({
                    "value": _dump(node),
                    "line": _location(node),
                })

    visit_body(tree.body, module_level=True)
    imports.sort(key=lambda item: (item["value"], item["line"] or 0))
    return symbols, imports


def _record(path: str, symbol: str, change_type: str, old: Any = None,
            new: Any = None, line_before: int | None = None,
            line_after: int | None = None, **metadata: Any) -> dict[str, Any]:
    item = {
        "file_path": path,
        "symbol": symbol,
        "change_type": change_type,
        "old_value": old,
        "new_value": new,
        "line_before": line_before,
        "line_after": line_after,
    }
    if metadata:
        item["metadata"] = metadata
    return item


def _rename_fingerprint(info: dict[str, Any]) -> str | None:
    # Rename inference is deliberately limited to non-private top-level symbols.
    if "." in info.get("name", "") or info.get("name", "").startswith("_"):
        return None
    if info["kind"] == "function":
        if not info.get("rename_eligible", True):
            return None
        return info["body"] + "|" + info["signature"]["args"]
    if info["kind"] == "class":
        return info["body"]
    return None


def compare_snapshots(before_root: str | Path, after_root: str | Path) -> dict[str, Any]:
    """Compare two source roots and return JSON-compatible changes and parse errors."""
    before_root, after_root = Path(before_root), Path(after_root)
    before_files = {p.relative_to(before_root).as_posix(): p for p in before_root.rglob("*.py")}
    after_files = {p.relative_to(after_root).as_posix(): p for p in after_root.rglob("*.py")}
    changes: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    def parse_files(files: dict[str, Path]) -> dict[str, tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]]:
        parsed = {}
        for rel in sorted(files):
            try:
                parsed[rel] = _collect(files[rel].read_text(encoding="utf-8"), rel)
            except (SyntaxError, UnicodeDecodeError, OSError) as exc:
                errors.append({"file_path": rel, "error_type": type(exc).__name__, "message": str(exc)})
        return parsed

    old_parsed, new_parsed = parse_files(before_files), parse_files(after_files)

    for rel in sorted(set(before_files) | set(after_files)):
        if rel not in before_files:
            changes.append(_record(rel, "@file", "file_added", new_value=rel))
            continue
        if rel not in after_files:
            changes.append(_record(rel, "@file", "file_deleted", old_value=rel))
            continue
        if rel not in old_parsed or rel not in new_parsed:
            continue

        old_symbols, old_imports = old_parsed[rel]
        new_symbols, new_imports = new_parsed[rel]
        removed, added = set(old_symbols) - set(new_symbols), set(new_symbols) - set(old_symbols)

        # Infer only unique, non-private, top-level function/class renames.
        old_by_fp: dict[str, list[str]] = {}
        new_by_fp: dict[str, list[str]] = {}
        for name in removed:
            info = dict(old_symbols[name], name=name)
            fp = _rename_fingerprint(info)
            if fp:
                old_by_fp.setdefault(fp, []).append(name)
        for name in added:
            info = dict(new_symbols[name], name=name)
            fp = _rename_fingerprint(info)
            if fp:
                new_by_fp.setdefault(fp, []).append(name)
        renamed_old, renamed_new = set(), set()
        for fp in sorted(set(old_by_fp) & set(new_by_fp)):
            if len(old_by_fp[fp]) == len(new_by_fp[fp]) == 1:
                old_name, new_name = old_by_fp[fp][0], new_by_fp[fp][0]
                renamed_old.add(old_name)
                renamed_new.add(new_name)
                changes.append(_record(rel, new_name, f"{old_symbols[old_name]['kind']}_renamed",
                                       old_name, new_name, old_symbols[old_name]["line"],
                                       new_symbols[new_name]["line"]))

        for name in sorted(removed - renamed_old):
            info = old_symbols[name]
            changes.append(_record(rel, name, f"{info['kind']}_removed",
                                   old_value=info, line_before=info["line"]))
        for name in sorted(added - renamed_new):
            info = new_symbols[name]
            changes.append(_record(rel, name, f"{info['kind']}_added",
                                   new_value=info, line_after=info["line"]))

        for name in sorted(set(old_symbols) & set(new_symbols)):
            old, new = old_symbols[name], new_symbols[name]
            if old["kind"] != new["kind"]:
                changes.append(_record(rel, name, "symbol_kind_changed", old, new,
                                       old["line"], new["line"]))
                continue
            if old["kind"] == "function":
                old_args, new_args = old["args"], new["args"]
                for arg in sorted(set(old_args) | set(new_args)):
                    if arg not in old_args:
                        kind = "parameter_added"
                    elif arg not in new_args:
                        kind = "parameter_removed"
                    elif old_args[arg]["kind"] != new_args[arg]["kind"]:
                        kind = "parameter_kind_changed"
                    elif old_args[arg]["default"] != new_args[arg]["default"]:
                        kind = "parameter_default_changed"
                    else:
                        continue
                    changes.append(_record(rel, f"{name}.{arg}", kind,
                                           old_args.get(arg), new_args.get(arg),
                                           old["line"], new["line"]))
                # Pair a removed and added parameter only when there is one unambiguous candidate.
                removed_args = sorted(set(old_args) - set(new_args))
                added_args = sorted(set(new_args) - set(old_args))
                if len(removed_args) == len(added_args) == 1:
                    old_arg, new_arg = removed_args[0], added_args[0]
                    changes = [c for c in changes if not (
                        c["file_path"] == rel and c["symbol"] in
                        {f"{name}.{old_arg}", f"{name}.{new_arg}"} and
                        c["change_type"] in {"parameter_added", "parameter_removed"}
                    )]
                    changes.append(_record(rel, f"{name}.{old_arg}->{new_arg}",
                                           "parameter_renamed", old_args[old_arg],
                                           new_args[new_arg], old["line"], new["line"]))
            elif old["kind"] == "assignment" and (
                old["value"] != new["value"] or old["annotation"] != new["annotation"]
            ):
                changes.append(_record(rel, name, "module_assignment_changed",
                                       old, new, old["line"], new["line"]))

        old_import_set = {item["value"]: item for item in old_imports}
        new_import_set = {item["value"]: item for item in new_imports}
        for value in sorted(set(old_import_set) - set(new_import_set)):
            changes.append(_record(rel, "@imports", "import_removed", value, None,
                                   old_import_set[value]["line"], None))
        for value in sorted(set(new_import_set) - set(old_import_set)):
            changes.append(_record(rel, "@imports", "import_added", None, value,
                                   None, new_import_set[value]["line"]))

    changes.sort(key=lambda item: (
        item["file_path"], item["symbol"], item["change_type"],
        item["line_before"] or 0, item["line_after"] or 0,
    ))
    errors.sort(key=lambda item: (item["file_path"], item["error_type"], item["message"]))
    return {"changes": changes, "errors": errors}
