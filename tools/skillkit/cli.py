from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import re
import yaml
import tempfile
import os
import difflib
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT / "shared"
WORKFLOWS = ROOT / "workflows"
DOMAINS = ROOT / "domains"
PLUGINS = ROOT / "plugins"
PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
REVIEW_MODES = ("staged-review-workflow", "branch-review-workflow")
REVIEW_TOOLS = {
    "Review": ["read", "search", "execute", "ask_user", "ado/*", "ado-remote-mcp/*"],
    "Reviewer": ["read", "search"],  # Also reads SDD task packages in VS Code.
    "Security Reviewer": [],
    "Review Validator": [],
}
REVIEW_SCRIPTS = ("snapshot", "evidence", "preflight", "finalize", "dispatch", "copilot", "packets", "preferences", "focus")
COPILOT_RUNTIME = SHARED / "runtime/copilot"
COPILOT_MODULES = ("__init__", "acp", "codec", "diagnostics", "models", "picker", "preferences", "provider", "runtime",
                   "scheduler", "settings", "usage", "worker")

REMOVED_TERMS = {
    "agent-skills.review-dispatcher",
    "extensions/review-dispatcher",
    "reviewDispatcher.",
    "reviewDispatcher_",
    "playwright-cli",
    "fixing-motion-performance",
    "animation-performance",
    "frontend-debug-workflow",
    "frontend-task-preflight",
    "frontend-heavy-staged-review-workflow",
    "Frontend Debug",
    "Frontend Task Preflight",
    "Frontend Researcher",
    "Frontend Plan Reviewer",
    "Frontend Implementer",
    "Frontend Verifier",
}

OBSOLETE_SKILLS = {"frontend-debug-workflow", "frontend-task-preflight", "frontend-heavy-staged-review-workflow", "accessibility", "accessibility-compliance", "fixing-motion-performance", "animation-performance", "webapp-testing", "playwright-cli", "playwright-best-practices", "browser-testing-with-devtools", "using-superpowers", "react-router-declarative-mode", "react-router-data-mode", "react-router-framework-mode", "ag-grid", "tailwind-v4-shadcn", "vitest-testing", "playwright-mcp-usage", "openapi-to-typescript"}
FORBIDDEN_RUNTIME = re.compile(r"(?i)(?:\.kilo(?:code)?/|~/.kilo|\bkilo code\b)|\b(?:delegate_task|new_task|attempt_completion|ask_followup_question|switch_mode|apply_diff|write_to_file|webapp-testing|playwright-best-practices|browser-testing-with-devtools)\b|\bsuperpowers:[a-z0-9-]+")


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def plugin_names(value: str) -> list[str]:
    if value == "all":
        return sorted(path.name for path in DOMAINS.iterdir() if (path / "plugin.config.json").is_file())
    if value:
        return [value]
    return []


def load_plugin(plugin: str) -> tuple[dict, Path]:
    config_path = DOMAINS / plugin / "plugin.config.json"
    if not config_path.is_file():
        raise ValueError(f"Unknown plugin: {plugin}")
    return read_json(config_path), config_path.parent


def copy_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)


def remove_tree(path: Path) -> None:
    if not path.exists():
        return

    def remove_readonly(func, target, exc) -> None:
        del exc
        Path(target).chmod(0o666)
        func(target)

    shutil.rmtree(path, onerror=remove_readonly)


def remove_generated_junk(root: Path) -> None:
    def remove_readonly(func, target, exc) -> None:
        del exc
        Path(target).chmod(0o666)
        func(target)

    for path in sorted(root.rglob("__pycache__"), reverse=True):
        if path.is_dir():
            shutil.rmtree(path, onerror=remove_readonly)
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in {".pyc", ".pyo"}:
            path.unlink()


def render_template(text: str, domain_id: str, title: str) -> str:
    text = text.replace("{{Domain}}", title).replace("{{domain}}", domain_id)
    text = re.sub(
        r"\]\(\.\./\.\./domains/([^)\s]+)\)",
        r"](https://github.com/stu95256/agent-skills/blob/main/domains/\1)",
        text,
    )
    return text


def copy_rendered_tree(source: Path, destination: Path, domain_id: str, title: str) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for source_path in source.rglob("*"):
        relative = source_path.relative_to(source)
        target = destination / relative
        if source_path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif source_path.is_file():
            if source_path.suffix in {".pyc", ".pyo"} or source_path.name == "__pycache__":
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if source_path.suffix in {".md", ".json", ".txt", ".yml", ".yaml"}:
                target.write_text(
                    render_template(source_path.read_text(encoding="utf-8"), domain_id, title),
                    encoding="utf-8",
                )
            else:
                shutil.copy2(source_path, target)


def workflow_components(config: dict, kind: str, *, domain_sources: bool = False):
    for name in config.get("workflows", []):
        root = WORKFLOWS / name
        manifest = read_json(root / "workflow.json")
        if domain_sources and manifest.get("catalog") == "shared":
            continue
        for component in manifest[kind]:
            yield root, component


def tracked_skills(config: dict, domain_root: Path) -> dict[str, Path]:
    skills = {path.name: path for path in skill_directories(domain_root / "skills")}
    for root, slug in workflow_components(config, "skills", domain_sources=True):
        skills[slug] = root / "skills" / slug
    return skills


def implementation_files():
    """Only ship the controller, its offline exercise and its plan resources."""
    root = WORKFLOWS / "implementation"
    for name in ("implementation", "implementation_git", "implementation_ledger", "implementation_orders",
                 "implementation_paths", "implementation_preferences", "implementation_source", "implementation_strategy", "implementation_tdd", "implementation_workers"):
        yield root / "engine" / f"{name}.py", f"scripts/{name}.py"
    yield root / "engine/implementation_probe.cjs", "scripts/implementation_probe.cjs"
    for name in ("check.mjs", "data.json", "index.html", "orders.mjs"):
        yield root / "engine/fixtures/orders" / name, f"scripts/fixtures/orders/{name}"
    for name in ("protocol.schema.json", "plan.example.json"):
        yield root / "docs/implementation" / name, f"references/{name}"


def build_plugin(plugin: str, output: Path | None = None) -> Path:
    config, domain_root = load_plugin(plugin)
    domain = config["domain"]
    domain_id = str(domain["id"])
    title = str(domain["title"])
    shared = config.get("shared", {})

    output = output or PLUGINS / plugin
    if output.exists():
        remove_tree(output)
    output.mkdir(parents=True)

    manifest = {
        "$schema": PLUGIN_SCHEMA,
        "name": config["name"],
        "version": config["version"],
        "description": config["description"],
    }
    (output / "plugin.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    skills_out = output / "skills"
    skills_out.mkdir()
    if config.get("workflows"):
        runtime = output / "runtime/copilot"
        runtime.mkdir(parents=True)
        for name in COPILOT_MODULES:
            shutil.copyfile(COPILOT_RUNTIME / f"{name}.py", runtime / f"{name}.py")
    slugs: set[str] = set()

    # Domain skills are copied first so duplicate detection covers every source.
    domain_skills = domain_root / "skills"
    if domain_skills.is_dir():
        for skill in sorted(domain_skills.iterdir()):
            if not skill.is_dir():
                continue
            if not (skill / "SKILL.md").is_file():
                continue
            slug = skill.name
            if slug in slugs:
                raise ValueError(f"Duplicate skill slug '{slug}' in plugin '{plugin}'")
            slugs.add(slug)
            shutil.copytree(skill, skills_out / slug)
            # Point domain skill references at the vendored review workflow in this plugin.
            for markdown in (skills_out / slug).rglob("*.md"):
                content = markdown.read_text(encoding="utf-8")
                pattern = r"\.\./\.\./\.\./\.\./workflows/review/skills/staged-review-workflow/references/([a-z0-9-]+\.md)"
                filenames = set(re.findall(pattern, content))
                for filename in filenames:
                    target_ref = skills_out / "staged-review-workflow" / "references" / filename
                    relative = Path(os.path.relpath(target_ref, markdown.parent)).as_posix()
                    content = re.sub(pattern.replace("([a-z0-9-]+\\.md)", re.escape(filename)), relative, content)
                if filenames:
                    markdown.write_text(content, encoding="utf-8")

    components = [(SHARED, slug) for slug in shared.get("skills", [])]
    components.extend(workflow_components(config, "skills"))
    for root, slug in components:
        source = root / "skills" / slug
        if not (source / "SKILL.md").is_file():
            raise ValueError(f"Missing skill entry point: {source}")
        if slug in slugs:
            raise ValueError(f"Duplicate skill slug '{slug}' in plugin '{plugin}'")
        slugs.add(slug)
        destination = skills_out / slug
        if slug == "incremental-implementation":
            for resource, relative in implementation_files():
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(resource, target)
        if slug in REVIEW_MODES:
            review_core = root / "core" / "references"
            if review_core.is_dir():
                for source_file in review_core.glob("*"):
                    if source_file.is_file():
                        target = destination / "references" / source_file.name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(
                            render_template(source_file.read_text(encoding="utf-8"), domain_id, title),
                            encoding="utf-8",
                        )
        if slug == "branch-review-workflow":
            staged_support = root / "skills" / "staged-review-workflow"
            for support_dir in ("references", "scripts", "templates"):
                source_dir = staged_support / support_dir
                if source_dir.is_dir():
                    copy_rendered_tree(source_dir, destination / support_dir, domain_id, title)
            shared_overlay = domain_root / "overlays" / "staged-review-workflow"
            if shared_overlay.is_dir():
                copy_rendered_tree(shared_overlay, destination, domain_id, title)
        # Mode-specific adapters override shared support. Apply the domain last.
        copy_rendered_tree(source, destination, domain_id, title)
        overlay = domain_root / "overlays" / slug
        if overlay.is_dir():
            copy_rendered_tree(overlay, destination, domain_id, title)

    agents_out = output / "com.github.copilot" / "agents"
    rules_out = output / "com.github.copilot" / "rules"
    agents_out.mkdir(parents=True)
    rules_out.mkdir(parents=True)

    for common in shared.get("commonAgents", []):
        source = SHARED / "agents" / "common" / f"{common}.agent.md"
        if not source.is_file():
            raise ValueError(f"Plugin '{plugin}' references missing common agent '{common}'")
        text = render_template(source.read_text(encoding="utf-8"), domain_id, title).replace("](../skills/", "](../../skills/")
        (agents_out / source.name).write_text(text, encoding="utf-8")

    for root, agent in workflow_components(config, "agents"):
        source = root / "agents" / f"{agent}.agent.md"
        if not source.is_file():
            raise ValueError(f"Plugin '{plugin}' references missing workflow agent '{agent}'")
        text = render_template(source.read_text(encoding="utf-8"), domain_id, title).replace("](../skills/", "](../../skills/")
        # CLI IDs come from filenames. Never overwrite an earlier role of the same ID.
        agent_id = f"{domain_id}-{agent}"
        rendered_file = agents_out / f"{agent_id}.agent.md"
        if rendered_file.exists():
            raise ValueError(f"Duplicate agent ID: {agent_id}")
        rendered_file.write_text(text, encoding="utf-8")

    instructions = shared.get("instructions", [])
    for instruction in instructions:
        source = SHARED / "instructions" / f"{instruction}.instructions.md"
        if not source.is_file():
            raise ValueError(f"Plugin '{plugin}' references missing shared instruction '{instruction}'")
        target = rules_out / source.name
        target.write_text(
            render_template(source.read_text(encoding="utf-8"), domain_id, title),
            encoding="utf-8",
        )

    domain_instructions = domain_root / "instructions"
    if domain_instructions.is_dir():
        for source in domain_instructions.glob("*.instructions.md"):
            target = rules_out / source.name
            target.write_text(
                render_template(source.read_text(encoding="utf-8"), domain_id, title),
                encoding="utf-8",
            )

    setup_guide = SHARED / "docs" / "VS_CODE_CHAT_SETUP.zh-TW.md"
    if setup_guide.is_file():
        output_docs = output / "docs"
        output_docs.mkdir(parents=True, exist_ok=True)
        (output_docs / setup_guide.name).write_text(
            render_template(setup_guide.read_text(encoding="utf-8"), domain_id, title).replace(
                "../../workflows/review/skills/", "../skills/"
            ),
            encoding="utf-8",
        )

    remove_generated_junk(output)
    link_errors = validate_relative_links(output)
    if link_errors:
        raise ValueError("Invalid plugin links:\n" + "\n".join(link_errors))
    return output


def skill_directories(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return sorted(path for path in root.iterdir() if path.is_dir() and (path / "SKILL.md").is_file())


def validate_relative_links(output: Path) -> list[str]:
    errors: list[str] = []
    for path in output.rglob("*"):
        if not path.is_file() or path.suffix not in {".md", ".txt"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in re.finditer(r"\]\(([^)#]+)(?:#[^)]+)?\)", text):
            target = match.group(1).strip()
            if target.startswith(("http://", "https://", "mailto:", "#", "/")):
                continue
            target_path = (path.parent / target).resolve()
            if not target_path.is_relative_to(output.resolve()):
                errors.append(f"{path.relative_to(output)} links outside plugin: {target}")
            elif not target_path.exists():
                errors.append(f"{path.relative_to(output)} links to missing relative target {target}")
    return errors


def validate_review_runtime(output: Path, config: dict, agents: dict) -> list[str]:
    """Keep the CLI role IDs, permissions and packaged engine in sync across both modes."""
    errors = []
    domain = config["domain"]
    title = domain["title"]
    if config["name"] != f"{domain['id']}-skill" or title.lower() != domain["id"]:
        errors.append("Review plugin name and domain differ")
    for role, tools in REVIEW_TOOLS.items():
        name = f"{title} {role}"
        agent_id = name.lower().replace(" ", "-")
        if name not in agents:
            errors.append(f"Missing CLI review agent: {name}")
            continue
        path, data = agents[name]
        if path.name != f"{agent_id}.agent.md":
            errors.append(f"Unexpected CLI agent ID for {name}: {path.name}")
        keys = {"name", "description", "tools"}
        text = path.read_text(encoding="utf-8")
        if role == "Review":
            keys.add("disable-model-invocation")
            if (data.get("disable-model-invocation") is not True
                    or "review_dispatch.py" not in text or "REVIEW_PLUGIN_DIR" not in text):
                errors.append(f"Missing top-level CLI review dispatch: {name}")
        else:
            keys.add("user-invocable")
            if f'role_probe set to "{agent_id}"' not in text:
                errors.append(f"Missing CLI role probe for {name}")
        if set(data) != keys or data.get("tools") != tools:
            errors.append(f"Invalid CLI frontmatter or tools: {name}")
        if "runSubagent" in text or "review-dispatcher" in text:
            errors.append(f"Unsupported CLI delegation: {name}")

    for mode in REVIEW_MODES:
        workflow = output / "skills" / mode
        for script in REVIEW_SCRIPTS:
            path = workflow / "scripts" / f"review_{script}.py"
            source = WORKFLOWS / "review" / "skills" / "staged-review-workflow" / "scripts" / path.name
            if (not path.is_file() or not source.is_file()
                    or path.read_text(encoding="utf-8") != source.read_text(encoding="utf-8")):
                errors.append(f"Missing or stale shared script: {path.relative_to(output)}")
        routing = workflow / "references" / "skill-routing.md"
        content = routing.read_text(encoding="utf-8") if routing.is_file() else ""
        for role in REVIEW_TOOLS:
            if role != "Review" and f"`{title} {role}`" not in content:
                errors.append(f"{mode} missing routing for {title} {role}")
        for rel in ("templates/subagent-prompt.md", "templates/validator-prompt.md",
                    "templates/validator-coverage-prompt.md", "templates/validator-claims-prompt.md",
                    "templates/final-report.md", "references/batch-dispatch.md"):
            if not (workflow / rel).is_file():
                errors.append(f"{mode} missing review resource: {rel}")
    return errors


def validate_catalog(output: Path, config: dict, domain_root: Path) -> list[str]:
    errors: list[str] = []
    if config.get("workflows"):
        runtime = output / "runtime/copilot"
        for name in COPILOT_MODULES:
            module = COPILOT_RUNTIME / f"{name}.py"
            target = runtime / module.name
            if not module.is_file() or not target.is_file() or target.read_bytes() != module.read_bytes():
                errors.append(f"Missing or stale Copilot runtime: {target.relative_to(output)}")
        for extra in runtime.glob("*.py"):
            if extra.stem not in COPILOT_MODULES:
                errors.append(f"Unexpected Copilot module: {extra.name}")
    expected = config.get("expected", {})
    skills = skill_directories(output / "skills")
    slugs = {path.name for path in skills}
    if slugs & OBSOLETE_SKILLS:
        errors.append(f"Obsolete skill directories: {sorted(slugs & OBSOLETE_SKILLS)}")
    for missing in set(expected.get("workflows", [])) - slugs:
        errors.append(f"Missing workflow skill: {missing}")

    def frontmatter(path: Path) -> dict:
        try:
            text = path.read_text(encoding="utf-8-sig")
            parts = text.split("\n---\n", 1)
            if not text.startswith("---\n") or len(parts) != 2 or not parts[1].strip():
                raise ValueError("missing frontmatter or body")
            data = yaml.safe_load(parts[0][4:])
            if not isinstance(data, dict):
                raise ValueError("frontmatter must be a mapping")
            return data
        except (ValueError, yaml.YAMLError) as exc:
            errors.append(f"{path.relative_to(output)}: {exc}")
            return {}

    skill_keys = {"name", "description", "license", "allowed-tools", "compatibility", "metadata", "argument-hint", "user-invocable", "disable-model-invocation", "context"}
    for skill in skills:
        data = frontmatter(skill / "SKILL.md")
        body = (skill / "SKILL.md").read_text(encoding="utf-8-sig").split("\n---\n", 1)[-1]
        if re.search(r"\b(?:WebFetch|WebSearch|TodoWrite)\b|Bash\(", body):
            errors.append(f"Foreign skill runtime tool: {skill.name}")
        if data.get("context") == "fork" and "agent/runSubagent" in body:
            errors.append(f"Forked skill requires nested delegation: {skill.name}")
        if data.get("name") != skill.name or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill.name) or len(skill.name) > 64:
            errors.append(f"Invalid skill name: {skill.name}")
        description = data.get("description")
        if not isinstance(description, str) or not 0 < len(description.strip()) <= 1024:
            errors.append(f"Invalid skill description: {skill.name}")
        if set(data) - skill_keys:
            errors.append(f"Unsupported skill frontmatter in {skill.name}: {sorted(set(data) - skill_keys)}")
        for flag in ("user-invocable", "disable-model-invocation"):
            if flag in data and not isinstance(data[flag], bool):
                errors.append(f"Invalid {flag}: {skill.name}")
        if "context" in data and data["context"] != "fork":
            errors.append(f"Invalid context: {skill.name}")
        if "argument-hint" in data and not isinstance(data["argument-hint"], str):
            errors.append(f"Invalid argument-hint: {skill.name}")
        metadata = data.get("metadata")
        if metadata is not None and (not isinstance(metadata, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in metadata.items())):
            errors.append(f"Invalid metadata: {skill.name}")

    parsed = {}
    selectors = {}
    agents_dir = output / "com.github.copilot" / "agents"
    for path in agents_dir.rglob("*.md"):
        # CLI also loads nested profiles and plain .md files. The catalog uses one flat ID per role.
        if path.parent != agents_dir or not path.name.endswith(".agent.md"):
            errors.append(f"Unexpected CLI agent path: {path.relative_to(agents_dir)}")
            continue
        data = frontmatter(path)
        name = data.get("name")
        if not isinstance(name, str) or not name.strip() or name in parsed:
            errors.append(f"Missing or duplicate agent name: {path.name}")
            continue
        # --agent accepts either a file ID or a display name. A cross-match
        # selects the first loaded agent and can silently change the role.
        for selector in {name.casefold(), path.name.removesuffix(".agent.md").casefold()}:
            if selector in selectors:
                errors.append(f"Ambiguous CLI agent selector {selector}: {selectors[selector]}, {path.name}")
            selectors[selector] = path.name
        parsed[name] = (path, data)
        if not isinstance(data.get("description"), str) or not data["description"].strip():
            errors.append(f"Missing agent description: {name}")
        unknown = set(data) - {"name", "description", "tools", "agents", "model", "user-invocable", "disable-model-invocation", "target", "handoffs", "hooks"}
        if unknown or data.get("target") not in (None, "vscode"):
            errors.append(f"Invalid agent frontmatter: {name}")
    names = set(parsed)
    workers = set(expected.get("workers", []))
    coordinators = set(expected.get("coordinators", []))
    for missing in (workers | coordinators) - names:
        errors.append(f"Missing expected agent: {missing}")
    referenced = set()
    review_agents = set()
    if "implementation" in config.get("workflows", []):
        title = config["domain"]["title"]
        impl_name = f"{title} Implementation"
        if impl_name not in parsed:
            errors.append(f"Missing CLI implementation agent: {impl_name}")
        else:
            impl_path, impl_data = parsed[impl_name]
            impl_text = impl_path.read_text(encoding="utf-8")
            if (set(impl_data) != {"name", "description", "tools", "disable-model-invocation"}
                    or impl_data.get("disable-model-invocation") is not True
                    or impl_data.get("tools") != ["read", "search", "execute"]
                    or "implementation.py" not in impl_text
                    or "runSubagent" in impl_text):
                errors.append(f"Invalid CLI implementation coordinator: {impl_name}")
        for source, relative in implementation_files():
            target = output / "skills/incremental-implementation" / relative
            if not target.is_file() or target.read_text(encoding="utf-8") != source.read_text(encoding="utf-8"):
                errors.append(f"Missing or stale implementation resource: {relative}")
        for relative in ("frontend-design-workflow/references/handoff.schema.json",
                         "staged-review-workflow/scripts/review_dispatch.py"):
            if not (output / "skills" / relative).is_file():
                errors.append(f"Missing implementation dependency: {relative}")
    if "requiredExtension" in config:
        errors.append("Unsupported requiredExtension in CLI plugin")
    if "review" in config.get("workflows", []):
        errors.extend(validate_review_runtime(output, config, parsed))
        title = config["domain"]["title"]
        review_agents = {f"{title} {role}" for role in REVIEW_TOOLS}
        referenced.update(review_agents - {f"{title} Review"})
    for name, (path, data) in parsed.items():
        # Only coordinators belong in the picker, including for CLI-backed workflows.
        if data.get("user-invocable", True) is not (name in coordinators):
            errors.append(f"Invalid agent picker visibility: {name}")
        if name in review_agents:
            continue
        tools, roster = data.get("tools"), data.get("agents", [])
        # Design inherits the host tool selection because MCP server IDs vary by workspace.
        if name == "Frontend Design" and config["name"] == "frontend-skill":
            if set(data) != {"name", "description", "disable-model-invocation"} or data.get("disable-model-invocation") is not True:
                errors.append("Frontend Design requires manual selection and host-managed tools")
            continue
        if not isinstance(tools, list) or not all(isinstance(item, str) for item in tools):
            errors.append(f"Invalid agent tools: {name}")
            tools = []
        unknown_tools = set(tools) - {"agent", "read", "search", "edit", "execute", "web", "ado/*", "ado-remote-mcp/*"}
        if unknown_tools:
            errors.append(f"Unknown agent tools for {name}: {sorted(unknown_tools)}")
        if not isinstance(roster, list) or not all(isinstance(item, str) for item in roster):
            errors.append(f"Invalid agent roster: {name}")
            continue
        referenced.update(roster)
        if set(roster) - names:
            errors.append(f"Unresolved agents in {name}: {sorted(set(roster) - names)}")
        if roster and (data.get("disable-model-invocation") is not True or "agent" not in tools):
            errors.append(f"Invalid coordinator delegation: {name}")
        if roster and "#tool:agent/runSubagent" not in path.read_text(encoding="utf-8"):
            errors.append(f"Missing subagent tool reference: {name}")
        if name in workers and (data.get("agents") != [] or data.get("user-invocable") is not False or data.get("disable-model-invocation") is True or "agent" in tools):
            errors.append(f"Invalid worker permissions: {name}")
        for handoff in data.get("handoffs", []) or []:
            if not isinstance(handoff, dict) or handoff.get("agent") not in names:
                errors.append(f"Invalid handoff: {name}")
    if workers - referenced:
        errors.append(f"Unreferenced workers: {sorted(workers - referenced)}")
    for path in (output / "com.github.copilot" / "rules").glob("*.instructions.md"):
        data = frontmatter(path)
        if set(data) - {"description", "applyTo"} or not all(isinstance(data.get(key), str) and data[key].strip() for key in ("description", "applyTo")):
            errors.append(f"Invalid instruction frontmatter: {path.name}")
    guide = expected.get("usageGuide")
    if guide and not (domain_root / guide).is_file():
        errors.append(f"Missing domain usage guide: {guide}")
    elif guide:
        guide_text = (domain_root / guide).read_text(encoding="utf-8")
        for coordinator in expected.get("coordinators", []):
            if coordinator not in guide_text:
                errors.append(f"Usage guide missing coordinator: {coordinator}")
    return errors


def validate_plugin(plugin: str) -> list[str]:
    config, domain_root = load_plugin(plugin)
    output = PLUGINS / plugin
    errors: list[str] = []
    if not output.is_dir():
        return [f"Plugin output is missing: {output}"]

    manifest_path = output / "plugin.json"
    if not manifest_path.is_file():
        errors.append("Missing plugin.json")
    else:
        manifest = read_json(manifest_path)
        if manifest.get("$schema") != PLUGIN_SCHEMA:
            errors.append("plugin.json must declare the Agent Plugins 1.0 schema")
        if "type" in manifest:
            errors.append("Agent Plugins 1.0 does not support a top-level type field")
        if manifest.get("name") != config["name"]:
            errors.append("plugin.json name differs from plugin.config.json")

    skills = skill_directories(output / "skills")
    agents = list((output / "com.github.copilot" / "agents").glob("*.agent.md")) if (output / "com.github.copilot" / "agents").is_dir() else []
    instructions = list((output / "com.github.copilot" / "rules").glob("*.instructions.md")) if (output / "com.github.copilot" / "rules").is_dir() else []
    expected = config.get("expected", {})

    if "skills" in expected and len(skills) != expected["skills"]:
        errors.append(f"Expected {expected['skills']} skills, found {len(skills)}")
    if "agents" in expected and len(agents) != expected["agents"]:
        errors.append(f"Expected {expected['agents']} agents, found {len(agents)}")
    if "instructions" in expected and len(instructions) != expected["instructions"]:
        errors.append(f"Expected {expected['instructions']} instructions, found {len(instructions)}")

    slugs = [path.name for path in skills]
    duplicates = sorted({slug for slug in slugs if slugs.count(slug) > 1})
    if duplicates:
        errors.append("Duplicate skill slugs: " + ", ".join(duplicates))

    for path in output.rglob("*.md"):
        if path.is_file():
            content = path.read_text(encoding="utf-8", errors="replace")
            for removed in REMOVED_TERMS:
                if removed in content:
                    errors.append(f"Forbidden removed term '{removed}' remains in {path.relative_to(output)}")

    for runtime_root in (output / "skills", output / "com.github.copilot"):
        for path in runtime_root.rglob("*"):
            if path.is_file() and (path.suffix.lower() in {".md", ".json", ".jsonc"} or ("scripts" in path.parts and path.suffix.lower() in {".py", ".sh", ".js", ".cjs", ".mjs"})):
                content = path.read_text(encoding="utf-8", errors="replace")
                for match in FORBIDDEN_RUNTIME.finditer(content):
                    # Only this skill uses the workspace directory for PR artifacts.
                    if (path == output / "skills" / "azure-devops-create-pr" / "SKILL.md"
                            and content.startswith(".kilo/PR/", match.start())):
                        continue
                    errors.append(f"Forbidden runtime term {match.group()!r}: {path.relative_to(output)}")
                    break

    errors.extend(validate_relative_links(output))
    errors.extend(validate_catalog(output, config, domain_root))

    for pycache in output.rglob("__pycache__"):
        errors.append(f"Generated __pycache__ remains: {pycache.relative_to(output)}")
    if list(output.rglob("*.pyc")):
        errors.append("Generated *.pyc remains in plugin output")

    return errors


def manifest_main(args: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="sync_sources.py manifest")
    parser.add_argument("--plugin", default="frontend")
    options = parser.parse_args(args)
    config, domain_root = load_plugin(options.plugin)
    sources_path = domain_root / "sources.json"
    if not sources_path.is_file():
        print(f"{options.plugin}: missing sources.json")
        return 1
    sources = read_json(sources_path)
    lines = [
        "# Skills Manifest",
        "",
        f"Generated for `{config['name']}`.",
        "",
        "| Skill | Source | Revision | License | Purpose |",
        "|---|---|---|---|---|",
    ]
    for slug, record in sorted(sources.items()):
        source = record.get("source", "project-curated")
        revision = record.get("commit", record.get("revision", "local"))
        license_name = record.get("license", "unknown")
        purpose = record.get("purpose", "")
        lines.append(f"| `{slug}` | {source} | `{revision}` | {license_name} | {purpose} |")
    target = domain_root / "SKILLS_MANIFEST.md"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {target.relative_to(ROOT)}")
    return 0


def sync_check(plugin: str) -> list[str]:
    config, domain_root = load_plugin(plugin)
    sources_path = domain_root / "sources.json"
    if not sources_path.is_file():
        return [f"{plugin}: missing sources.json"]
    sources = read_json(sources_path)
    errors: list[str] = []
    skills = tracked_skills(config, domain_root)
    for slug, record in sources.items():
        if slug not in skills or not (skills[slug] / "SKILL.md").is_file():
            errors.append(f"{plugin}: source references missing skill '{slug}'")
        if not all(isinstance(record.get(key), str) and record[key].strip() for key in ("source", "commit", "path", "license", "local_adaptations")):
            errors.append(f"{plugin}: incomplete source metadata for '{slug}'")
    for skill in skills.values():
        if skill.name not in sources:
            errors.append(f"{plugin}: missing source metadata for '{skill.name}'")
    return errors


def sync_remote(plugin: str) -> list[str]:
    """Fetch each primary pinned revision into temporary repositories and show local differences."""
    config, domain_root = load_plugin(plugin)
    sources = read_json(domain_root / "sources.json")
    skills = tracked_skills(config, domain_root)
    errors = sync_check(plugin)
    if errors:
        return errors
    with tempfile.TemporaryDirectory(prefix="skillkit-sync-") as temp:
        cache: dict[tuple[str, str], Path] = {}
        for slug, record in sorted(sources.items()):
            if record["source"] == "project-curated":
                continue
            match = re.search(r"\b[0-9a-f]{40}\b", record["commit"])
            path = record["path"].split(";", 1)[0].strip().strip("/")
            if not match or not path or ".." in Path(path).parts:
                errors.append(f"{slug}: primary commit/path is not machine-readable")
                continue
            commit, url = match.group(), record["source"]
            key = (url, commit)
            try:
                if key not in cache:
                    repo = Path(temp) / str(len(cache))
                    repo.mkdir()
                    subprocess.run(["git", "init", "--quiet", str(repo)], check=True, capture_output=True)
                    subprocess.run(["git", "-C", str(repo), "fetch", "--quiet", "--depth=1", url, commit], check=True, capture_output=True)
                    cache[key] = repo
                repo = cache[key]
                result = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", commit, "--", path], check=True, capture_output=True, text=True, encoding="utf-8")
                names = [name for name in result.stdout.splitlines() if name.startswith(path + "/")]
                if not names:
                    errors.append(f"{slug}: no files at {commit}:{path}")
                    continue
                local = skills[slug]
                upstream_names = {name[len(path) + 1:] for name in names}
                local_names = {p.relative_to(local).as_posix() for p in local.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix not in {".pyc", ".pyo"}}
                print(f"\n{slug}: primary {url}@{commit}:{path}")
                for name in sorted(upstream_names | local_names):
                    upstream = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{path}/{name}"], check=True, capture_output=True).stdout if name in upstream_names else b""
                    current = (local / name).read_bytes() if name in local_names else b""
                    if upstream != current or name not in upstream_names or name not in local_names:
                        try:
                            diff = difflib.unified_diff(upstream.decode("utf-8").splitlines(), current.decode("utf-8").splitlines(), fromfile=f"upstream/{name}", tofile=f"local/{name}", lineterm="")
                            rendered = "\n".join(diff)
                            print(rendered or f"File {'added locally' if name not in upstream_names else 'missing locally'}: {name}")
                        except UnicodeDecodeError:
                            print(f"Binary files differ: {name}")
                if ";" in record["path"]:
                    print("Additional retained sources require separate manual review.")
            except (OSError, subprocess.CalledProcessError) as exc:
                errors.append(f"{slug}: upstream check failed: {exc}")
    return errors


def build_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="build.py")
    parser.add_argument("--plugin", default="all", choices=["frontend", "backend", "all"])
    options = parser.parse_args(argv)
    try:
        names = plugin_names(options.plugin)
        for name in names:
            PLUGINS.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".build-", dir=PLUGINS) as temporary:
                built = build_plugin(name, Path(temporary) / name)
                output = PLUGINS / name
                remove_tree(output)
                shutil.move(str(built), str(output))
            print(f"Built {output.relative_to(ROOT)}")
        return 0
    except (KeyError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def validate_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="validate.py")
    parser.add_argument("--plugin", default="all", choices=["frontend", "backend", "all"])
    options = parser.parse_args(argv)
    names = plugin_names(options.plugin)
    all_errors: list[str] = []
    for name in names:
        for error in validate_plugin(name):
            all_errors.append(f"{name}: {error}")
    if all_errors:
        for error in all_errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    for name in names:
        config, _ = load_plugin(name)
        print(f"{name}: validation passed ({config['name']} {config['version']})")
    return 0


def sources_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sync_sources.py")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("manifest")
    check = subcommands.add_parser("check")
    check.add_argument("--plugin", default="frontend")
    check.add_argument("--remote", action="store_true", help="fetch and compare primary pinned upstream content")
    sync = subcommands.add_parser("sync", help="fetch pinned upstream and show diff without modifying local files")
    sync.add_argument("--plugin", default="frontend")
    sync.add_argument("--check", action="store_true", help="check only (the default; never overwrites)")
    options, remainder = parser.parse_known_args(argv)
    if options.command == "manifest":
        return manifest_main(remainder)
    if remainder:
        parser.error("unrecognized arguments: " + " ".join(remainder))
    remote = options.command == "sync" or options.remote
    errors = sync_remote(options.plugin) if remote else sync_check(options.plugin)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"{options.plugin}: " + ("primary upstream comparison completed" if remote else "local source metadata and skill presence passed; upstream not checked"))
    return 0
