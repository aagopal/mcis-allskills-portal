"""
MCIS AllSkills Marketplace Manager
===================================
Add, remove, list, and sync skills in the amaps-tools marketplace.

Usage:
    python manage.py list                          Show all plugins
    python manage.py add <name> <md_file>          Add a skill from an existing .md file
    python manage.py add <name> --blank            Create a blank skill scaffold
    python manage.py remove <name>                 Remove a plugin
    python manage.py import-all                    Import all .md files from ~/.claude/commands/
    python manage.py sync                          Regenerate index.html from marketplace.json
    python manage.py install <name>                Install a plugin via claude CLI
    python manage.py install --all                 Install all plugins via claude CLI
"""

import json, os, re, shutil, subprocess, sys, textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKETPLACE_JSON = ROOT / ".claude-plugin" / "marketplace.json"
PLUGINS_DIR = ROOT / "plugins"
INDEX_HTML = ROOT / "index.html"

# ── Helpers ──────────────────────────────────────────────────────────────────

def load_marketplace():
    with open(MARKETPLACE_JSON, encoding="utf-8") as f:
        return json.load(f)

def save_marketplace(data):
    with open(MARKETPLACE_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"  Updated {MARKETPLACE_JSON.relative_to(ROOT)}")

def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

def extract_frontmatter(md_text):
    """Extract description from YAML frontmatter if present."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", md_text, re.DOTALL)
    if m:
        for line in m.group(1).splitlines():
            if line.strip().startswith("description:"):
                desc = line.split(":", 1)[1].strip().strip('"').strip("'")
                return desc
    return ""

def extract_title(md_text):
    """Extract first # heading."""
    m = re.search(r"^#\s+(.+)$", md_text, re.MULTILINE)
    return m.group(1).strip() if m else ""

def guess_category(name, text):
    text_lower = (name + " " + text).lower()
    if any(w in text_lower for w in ["daily", "pre-run", "post-run", "prerun", "postrun"]):
        return "daily-ops"
    if any(w in text_lower for w in ["dashboard", "streamlit", "chart", "plotly"]):
        return "dashboards"
    if any(w in text_lower for w in ["analy", "pnl", "visualiz", "compare"]):
        return "analytics"
    if any(w in text_lower for w in ["load", "download", "sharepoint", "access"]):
        return "data-access"
    return "data-pipeline"

def guess_tags(name, text):
    text_lower = (name + " " + text).lower()
    candidates = [
        "amaps", "daily", "risk", "hotfile", "parquet", "excel", "csv",
        "snowflake", "pnl", "analytics", "dashboard", "streamlit",
        "sharepoint", "extract", "merge", "controls", "pipeline",
    ]
    return [t for t in candidates if t in text_lower][:5]

CATEGORY_ICONS = {
    "daily-ops":     {"icon": "&#9654;", "css": "daily-ops"},
    "analytics":     {"icon": "&#916;",  "css": "analytics"},
    "data-pipeline": {"icon": "&#8634;", "css": "data-pipeline"},
    "data-access":   {"icon": "&#9729;", "css": "data-access"},
    "dashboards":    {"icon": "&#128202;", "css": "dashboards"},
}

# ── Commands ─────────────────────────────────────────────────────────────────

def cmd_list():
    data = load_marketplace()
    plugins = data.get("plugins", [])
    if not plugins:
        print("No plugins in marketplace.")
        return
    print(f"\n  {'Name':<30} {'Version':<10} {'Category':<16} Description")
    print(f"  {'-'*30} {'-'*10} {'-'*16} {'-'*40}")
    for p in plugins:
        print(f"  {p['name']:<30} {p.get('version','—'):<10} {p.get('category','—'):<16} {p.get('description','')[:50]}")
    print(f"\n  Total: {len(plugins)} plugins in '{data['name']}' marketplace\n")


def cmd_add(name, md_file=None, blank=False):
    slug = slugify(name)
    data = load_marketplace()

    if any(p["name"] == slug for p in data["plugins"]):
        print(f"  ERROR: Plugin '{slug}' already exists. Remove it first or use a different name.")
        return

    plugin_dir = PLUGINS_DIR / slug
    skill_dir = plugin_dir / "skills" / slug
    claude_dir = plugin_dir / ".claude-plugin"

    skill_dir.mkdir(parents=True, exist_ok=True)
    claude_dir.mkdir(parents=True, exist_ok=True)

    if blank:
        md_content = textwrap.dedent(f"""\
        ---
        description: "{slug} skill — edit this description"
        ---

        # {name}

        Describe what this skill does here.

        ## Instructions

        Add step-by-step instructions for Claude to follow.
        """)
        desc = f"{name} — edit this description"
    elif md_file:
        src = Path(md_file)
        if not src.exists():
            print(f"  ERROR: File not found: {md_file}")
            return
        md_content = src.read_text(encoding="utf-8")
        desc = extract_frontmatter(md_content) or extract_title(md_content) or f"{name} skill"
        if not md_content.startswith("---"):
            md_content = f'---\ndescription: "{desc}"\n---\n\n{md_content}'
    else:
        print("  ERROR: Provide an .md file path or --blank")
        return

    (skill_dir / "SKILL.md").write_text(md_content, encoding="utf-8")
    print(f"  Created {skill_dir.relative_to(ROOT)}/SKILL.md")

    plugin_json = {"name": slug, "description": desc, "version": "1.0.0"}
    (claude_dir / "plugin.json").write_text(
        json.dumps(plugin_json, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"  Created {claude_dir.relative_to(ROOT)}/plugin.json")

    category = guess_category(slug, md_content)
    tags = guess_tags(slug, md_content)

    entry = {
        "name": slug,
        "source": f"./plugins/{slug}",
        "description": desc,
        "version": "1.0.0",
        "category": category,
        "tags": tags,
    }
    data["plugins"].append(entry)
    save_marketplace(data)

    regenerate_html(data)
    print(f"\n  Plugin '{slug}' added to marketplace.")
    print(f"  Install with: claude plugin install {slug}@{data['name']}\n")


def cmd_remove(name):
    slug = slugify(name)
    data = load_marketplace()

    before = len(data["plugins"])
    data["plugins"] = [p for p in data["plugins"] if p["name"] != slug]
    if len(data["plugins"]) == before:
        print(f"  ERROR: Plugin '{slug}' not found in marketplace.")
        return

    save_marketplace(data)

    plugin_dir = PLUGINS_DIR / slug
    if plugin_dir.exists():
        import time
        for attempt in range(3):
            try:
                shutil.rmtree(plugin_dir)
                print(f"  Deleted {plugin_dir.relative_to(ROOT)}/")
                break
            except PermissionError:
                if attempt < 2:
                    time.sleep(1)
                else:
                    print(f"  WARNING: Could not delete {plugin_dir.relative_to(ROOT)}/ (OneDrive lock). Delete manually.")

    regenerate_html(data)
    print(f"\n  Plugin '{slug}' removed from marketplace.\n")


def cmd_import_all():
    commands_dir = Path.home() / ".claude" / "commands"
    if not commands_dir.exists():
        print(f"  ERROR: {commands_dir} not found.")
        return

    data = load_marketplace()
    existing = {p["name"] for p in data["plugins"]}
    added = 0

    for md_file in sorted(commands_dir.glob("*.md")):
        slug = slugify(md_file.stem)
        if slug in existing:
            print(f"  SKIP: {slug} (already exists)")
            continue
        print(f"\n  Importing: {md_file.name} -> {slug}")
        cmd_add(md_file.stem, str(md_file))
        existing.add(slug)
        added += 1

    print(f"\n  Imported {added} new skill(s).\n")


def cmd_sync():
    data = load_marketplace()
    regenerate_html(data)
    print("  Portal index.html regenerated.\n")


def cmd_install(name=None, install_all=False):
    data = load_marketplace()
    marketplace_name = data["name"]

    if install_all:
        plugins = data["plugins"]
    elif name:
        slug = slugify(name)
        plugins = [p for p in data["plugins"] if p["name"] == slug]
        if not plugins:
            print(f"  ERROR: Plugin '{slug}' not found.")
            return
    else:
        print("  ERROR: Provide a plugin name or --all")
        return

    for p in plugins:
        cmd = f'claude plugin install {p["name"]}@{marketplace_name}'
        print(f"  Running: {cmd}")
        subprocess.run(cmd, shell=True)


# ── HTML Generator ───────────────────────────────────────────────────────────

def regenerate_html(data):
    plugins = data.get("plugins", [])
    marketplace_name = data["name"]

    categories = sorted(set(p.get("category", "other") for p in plugins))
    cat_labels = {
        "daily-ops": "Daily Ops", "analytics": "Analytics",
        "data-pipeline": "Data Pipeline", "data-access": "Data Access",
        "dashboards": "Dashboards", "other": "Other",
    }

    def card_html(p):
        cat = p.get("category", "other")
        ci = CATEGORY_ICONS.get(cat, {"icon": "&#128295;", "css": "data-pipeline"})
        tags_html = "".join(f'<span class="tag">{t}</span>' for t in p.get("tags", []))
        return f"""
    <div class="card" data-category="{cat}" onclick="showDetail('{p['name']}')">
      <div class="card-header">
        <div class="card-icon {ci['css']}">{ci['icon']}</div>
        <div>
          <div class="card-title">{p.get('description','').split(':')[0] if ':' in p.get('description','') else p['name'].replace('-',' ').title()}</div>
          <div class="card-version">v{p.get('version','1.0.0')}</div>
        </div>
      </div>
      <div class="card-desc">{p.get('description','No description.')}</div>
      <div class="card-tags">{tags_html}</div>
      <div class="card-footer">
        <span class="category-badge">{cat_labels.get(cat, cat).upper()}</span>
        <button class="install-btn" onclick="event.stopPropagation(); installPlugin('{p['name']}', this)">&#8595; Install</button>
      </div>
    </div>"""

    cards = "\n".join(card_html(p) for p in plugins)

    filter_btns = '<button class="filter-btn active" onclick="filter(\'all\', this)">All</button>\n'
    for c in categories:
        label = cat_labels.get(c, c.title())
        filter_btns += f'    <button class="filter-btn" onclick="filter(\'{c}\', this)">{label}</button>\n'

    install_all_cmds = " && ".join(
        f'claude plugin install {p["name"]}@{marketplace_name}' for p in plugins
    )
    install_all_html = " ".join(
        f'<span class="cmd">claude</span> <span class="arg">plugin install</span> <span class="flag">{p["name"]}@{marketplace_name}</span> <span class="comment">&amp;&amp;</span>'
        for p in plugins
    ).rstrip(' <span class="comment">&amp;&amp;</span>')

    js_detail_entries = []
    for p in plugins:
        skill_md = PLUGINS_DIR / p["name"] / "skills" / p["name"] / "SKILL.md"
        features = []
        if skill_md.exists():
            text = skill_md.read_text(encoding="utf-8")
            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith("- ") and len(stripped) > 10 and len(stripped) < 120:
                    features.append(stripped[2:])
                elif stripped.startswith("## Step") or stripped.startswith("### Step"):
                    features.append(stripped.lstrip("#").strip())
            features = features[:8]
        if not features:
            features = [p.get("description", "No details available.")]

        features_js = json.dumps(features)
        cat = p.get("category", "other")
        title = p.get("description", "").split(":")[0] if ":" in p.get("description", "") else p["name"].replace("-", " ").title()
        js_detail_entries.append(f"""  '{p["name"]}': {{
    title: {json.dumps(title)},
    desc: {json.dumps(p.get('description', ''))},
    features: {features_js},
    invoke: '/{p["name"]}:{p["name"]}',
    install: 'claude plugin install {p["name"]}@{marketplace_name}',
    requires: '{cat_labels.get(cat, cat)} skill'
  }}""")

    js_data = ",\n".join(js_detail_entries)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>MCIS AllSkills Portal</title>
<style>
  :root {{
    /* Apollo Brand Palette */
    --apollo-green: #007B63;
    --apollo-green-dark: #005C4A;
    --light-ecru: #FEF8F3;
    --ecru: #CAC2BA;
    --ecru-100: #E0DBD4;
    --ecru-600: #6B635C;
    --grey: #55585A;
    --soft-black: #333333;
    --white: #FFFFFF;
    --hint-of-mint: #BAFFC5;
    --saxe-blue: #395878;
    --ice-blue: #E3ECF6;
    --blue-200: #ABC7E5;
    --coral: #F67A6D;
    /* Semantic */
    --text: var(--soft-black);
    --text-dim: var(--grey);
    --text-on-dark: var(--light-ecru);
    --border: var(--ecru-100);
    --card-bg: var(--white);
    --radius: 12px;
    --radius-sm: 8px;
  }}
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{
    font-family: "Graphik", "Segoe UI", Arial, sans-serif;
    background: var(--light-ecru); color: var(--text); min-height: 100vh; overflow-x: hidden;
    font-size: 14px; line-height: 1.5;
  }}
  .container {{ max-width: 1280px; margin: 0 auto; padding: 0 24px; }}

  /* ── Hero Header ── */
  .hero {{
    background: var(--apollo-green);
    padding: 52px 0 44px;
    text-align: center;
    margin: 0 -24px;
    padding-left: 24px;
    padding-right: 24px;
  }}
  .logo-row {{ display: flex; align-items: center; justify-content: center; gap: 14px; margin-bottom: 10px; }}
  .logo-icon {{
    width: 48px; height: 48px; background: rgba(255,255,255,0.15);
    border-radius: 12px; display: flex; align-items: center; justify-content: center;
    font-size: 24px; color: var(--white); border: 1px solid rgba(255,255,255,0.2);
  }}
  h1 {{
    font-family: "Adobe Garamond Pro", "Times New Roman", Georgia, serif;
    font-size: 2.6rem; font-weight: 400; letter-spacing: -0.01em;
    color: var(--white);
  }}
  .subtitle {{ color: rgba(255,255,255,0.8); font-size: 1.05rem; margin-top: 10px; max-width: 600px; margin-left: auto; margin-right: auto; line-height: 1.6; }}

  /* ── Stats Bar ── */
  .stats-bar {{
    display: flex; justify-content: center; gap: 48px; padding: 28px 0 20px;
    border-bottom: 1px solid var(--border); margin-bottom: 24px;
  }}
  .stat {{ text-align: center; }}
  .stat-num {{ font-size: 1.8rem; font-weight: 600; color: var(--apollo-green); }}
  .stat-label {{ font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.1em; color: var(--text-dim); margin-top: 2px; }}

  /* ── Quick Start ── */
  .quickstart {{
    background: var(--white); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 28px 32px; margin: 0 0 24px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }}
  .quickstart h2 {{
    font-size: 1.05rem; font-weight: 600; margin-bottom: 18px;
    display: flex; align-items: center; gap: 10px; color: var(--soft-black);
  }}
  .steps {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }}
  .step {{
    background: var(--light-ecru); border: 1px solid var(--border);
    border-radius: var(--radius-sm); padding: 18px; position: relative;
  }}
  .step-num {{
    position: absolute; top: 12px; right: 14px; width: 26px; height: 26px; border-radius: 50%;
    background: var(--apollo-green); color: var(--white); display: flex; align-items: center;
    justify-content: center; font-size: 0.75rem; font-weight: 700;
  }}
  .step-title {{ font-weight: 600; font-size: 0.88rem; margin-bottom: 10px; color: var(--soft-black); }}
  .code-block {{
    background: var(--soft-black); border: 1px solid rgba(0,0,0,0.15); border-radius: 6px;
    padding: 10px 14px; font-family: 'Cascadia Code','Fira Code','SF Mono',Consolas,monospace;
    font-size: 0.8rem; line-height: 1.7; color: #e0dbd4; overflow-x: auto; position: relative;
    cursor: pointer; transition: border-color 0.2s;
  }}
  .code-block:hover {{ border-color: var(--apollo-green); }}
  .code-block .comment {{ color: #8a8580; }}
  .code-block .cmd {{ color: #BAFFC5; }}
  .code-block .arg {{ color: #ABC7E5; }}
  .code-block .flag {{ color: #E3ECF6; }}
  .copy-toast {{
    position: absolute; top: 6px; right: 8px; background: var(--apollo-green); color: var(--white);
    font-size: 0.7rem; padding: 2px 10px; border-radius: 4px; opacity: 0;
    transition: opacity 0.3s; pointer-events: none; font-family: "Segoe UI", sans-serif;
  }}
  .code-block.copied .copy-toast {{ opacity: 1; }}

  /* ── Filters ── */
  .filter-bar {{ display: flex; align-items: center; gap: 10px; margin-bottom: 22px; flex-wrap: wrap; }}
  .filter-bar label {{ font-size: 0.82rem; font-weight: 600; color: var(--text-dim); text-transform: uppercase; letter-spacing: 0.08em; }}
  .filter-btn {{
    background: var(--white); border: 1px solid var(--ecru); color: var(--text-dim);
    padding: 6px 18px; border-radius: 20px; font-size: 0.82rem; cursor: pointer;
    transition: all 0.2s; font-family: inherit;
  }}
  .filter-btn:hover {{ border-color: var(--apollo-green); color: var(--apollo-green); }}
  .filter-btn.active {{ background: var(--apollo-green); border-color: var(--apollo-green); color: var(--white); }}

  /* ── Plugin Grid ── */
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(380px, 1fr)); gap: 18px; margin-bottom: 56px; }}
  .card {{
    background: var(--card-bg); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 26px; transition: transform 0.2s, border-color 0.2s, box-shadow 0.2s;
    display: flex; flex-direction: column; cursor: pointer;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }}
  .card:hover {{
    transform: translateY(-2px); border-color: var(--apollo-green);
    box-shadow: 0 8px 24px rgba(0,123,99,0.1);
  }}
  .card-header {{ display: flex; align-items: flex-start; gap: 14px; margin-bottom: 14px; }}
  .card-icon {{
    width: 42px; height: 42px; min-width: 42px; border-radius: 10px;
    display: flex; align-items: center; justify-content: center; font-size: 18px; color: var(--white);
  }}
  .card-icon.daily-ops {{ background: var(--apollo-green); }}
  .card-icon.analytics {{ background: var(--saxe-blue); }}
  .card-icon.data-pipeline {{ background: #395878; background: linear-gradient(135deg, var(--saxe-blue), var(--blue-200)); color: var(--soft-black); }}
  .card-icon.data-access {{ background: var(--ecru-600); }}
  .card-icon.dashboards {{ background: var(--soft-black); }}
  .card-title {{ font-size: 1.05rem; font-weight: 600; color: var(--soft-black); margin-bottom: 2px; line-height: 1.3; }}
  .card-version {{ font-size: 0.73rem; color: var(--text-dim); font-family: monospace; }}
  .card-desc {{ color: var(--grey); font-size: 0.88rem; line-height: 1.6; flex: 1; margin-bottom: 16px; }}
  .card-tags {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 16px; }}
  .tag {{
    background: #E0FFE5; border: 1px solid #b0e8b8;
    color: var(--apollo-green); font-size: 0.72rem; padding: 3px 10px; border-radius: 12px; font-weight: 500;
  }}
  .card-footer {{ display: flex; align-items: center; justify-content: space-between; padding-top: 14px; border-top: 1px solid var(--border); }}
  .category-badge {{
    font-size: 0.73rem; text-transform: uppercase; letter-spacing: 0.07em; font-weight: 600;
    padding: 4px 12px; border-radius: 6px; background: var(--light-ecru); color: var(--ecru-600);
    border: 1px solid var(--ecru-100);
  }}
  .install-btn {{
    background: var(--apollo-green); color: var(--white); border: none; padding: 8px 20px;
    border-radius: var(--radius-sm); font-size: 0.82rem; font-weight: 600; cursor: pointer;
    transition: all 0.2s; font-family: inherit; display: flex; align-items: center; gap: 6px;
  }}
  .install-btn:hover {{ background: var(--apollo-green-dark); transform: scale(1.03); }}
  .install-btn.copied-btn {{ background: var(--apollo-green-dark); }}

  /* ── Detail Panel ── */
  .detail-overlay {{
    display: none; position: fixed; inset: 0; background: rgba(51,51,51,0.5);
    backdrop-filter: blur(3px); z-index: 100; align-items: center; justify-content: center; padding: 24px;
  }}
  .detail-overlay.open {{ display: flex; }}
  .detail-panel {{
    background: var(--white); border: 1px solid var(--border); border-radius: var(--radius);
    max-width: 720px; width: 100%; max-height: 85vh; overflow-y: auto; padding: 36px; position: relative;
    box-shadow: 0 20px 60px rgba(0,0,0,0.15);
  }}
  .detail-close {{
    position: absolute; top: 14px; right: 14px; background: var(--light-ecru);
    border: 1px solid var(--border); color: var(--grey); width: 34px; height: 34px;
    border-radius: 8px; cursor: pointer; font-size: 1.2rem; display: flex; align-items: center;
    justify-content: center; transition: all 0.2s;
  }}
  .detail-close:hover {{ background: var(--ecru-100); color: var(--soft-black); }}
  .detail-panel h2 {{ font-size: 1.35rem; font-weight: 600; margin-bottom: 8px; color: var(--soft-black); padding-right: 48px; }}
  .detail-panel .detail-desc {{ color: var(--grey); font-size: 0.92rem; line-height: 1.7; margin-bottom: 24px; }}
  .detail-section {{ margin-bottom: 20px; }}
  .detail-section h3 {{ font-size: 0.82rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--ecru-600); margin-bottom: 10px; font-weight: 600; }}
  .detail-section .code-block {{ font-size: 0.78rem; }}
  .detail-features {{ list-style: none; padding: 0; }}
  .detail-features li {{ padding: 8px 0; border-bottom: 1px solid var(--ecru-100); font-size: 0.88rem; color: var(--soft-black); display: flex; align-items: flex-start; gap: 10px; }}
  .detail-features li:last-child {{ border-bottom: none; }}
  .detail-features li::before {{ content: '\\2713'; color: var(--apollo-green); font-weight: 700; min-width: 18px; }}

  /* ── Footer ── */
  footer {{
    background: var(--apollo-green); color: rgba(255,255,255,0.85); text-align: center;
    padding: 32px 24px; margin: 0 -24px; font-size: 0.85rem;
  }}
  footer strong {{ color: var(--white); }}
  footer a {{ color: var(--hint-of-mint); text-decoration: none; }}
  footer a:hover {{ text-decoration: underline; color: var(--white); }}

  /* ── Responsive ── */
  @media (max-width: 768px) {{
    h1 {{ font-size: 1.8rem; }}
    .stats-bar {{ gap: 28px; }}
    .grid {{ grid-template-columns: 1fr; }}
    .steps {{ grid-template-columns: 1fr; }}
  }}

  /* ── Scrollbar ── */
  ::-webkit-scrollbar {{ width: 7px; }}
  ::-webkit-scrollbar-track {{ background: var(--light-ecru); }}
  ::-webkit-scrollbar-thumb {{ background: var(--ecru); border-radius: 4px; }}
  ::-webkit-scrollbar-thumb:hover {{ background: var(--grey); }}
</style>
</head>
<body>
<div class="container">
  <div class="hero">
    <div class="logo-row">
      <div class="logo-icon">A</div>
      <h1>MCIS AllSkills Portal</h1>
    </div>
    <p class="subtitle">Plug-and-play Claude Code skills for AMAPS risk data pipelines, analytics and dashboards. Install the marketplace once, then pick the skills you need.</p>
  </div>
  <div class="stats-bar">
    <div class="stat"><div class="stat-num">{len(plugins)}</div><div class="stat-label">Skills</div></div>
    <div class="stat"><div class="stat-num">{len(categories)}</div><div class="stat-label">Categories</div></div>
    <div class="stat"><div class="stat-num">v1.0</div><div class="stat-label">Release</div></div>
    <div class="stat"><div class="stat-num">1-Click</div><div class="stat-label">Install</div></div>
  </div>
  <div class="quickstart">
    <h2>Quick Start</h2>
    <div class="steps">
      <div class="step"><div class="step-num">1</div><div class="step-title">Add the Marketplace</div>
        <div class="code-block" onclick="copyCode(this)"><span class="copy-toast">Copied!</span><span class="comment"># Run in Claude Code CLI</span><br><span class="cmd">claude</span> <span class="arg">plugin marketplace add</span> <span class="flag">./amaps-marketplace</span></div>
      </div>
      <div class="step"><div class="step-num">2</div><div class="step-title">Install a Skill</div>
        <div class="code-block" onclick="copyCode(this)"><span class="copy-toast">Copied!</span><span class="comment"># Pick any plugin below</span><br><span class="cmd">claude</span> <span class="arg">plugin install</span> <span class="flag">&lt;plugin-name&gt;@{marketplace_name}</span></div>
      </div>
      <div class="step"><div class="step-num">3</div><div class="step-title">Use It</div>
        <div class="code-block" onclick="copyCode(this)"><span class="copy-toast">Copied!</span><span class="comment"># Inside a Claude Code session</span><br><span class="cmd">/&lt;plugin-name&gt;</span><span class="arg">:&lt;skill-name&gt;</span></div>
      </div>
    </div>
  </div>
  <div class="quickstart" style="background:var(--apollo-green);border-color:var(--apollo-green-dark);padding:22px 32px;">
    <h2 style="margin-bottom:12px;color:var(--white);">Install All {len(plugins)} Skills at Once</h2>
    <div class="code-block" onclick="copyCode(this)" style="font-size:0.76rem;background:#1a1a1a;">
      <span class="copy-toast">Copied!</span>{install_all_html}
    </div>
  </div>
  <div class="filter-bar" style="margin-top:28px;">
    <label>Filter:</label>
    {filter_btns}
  </div>
  <div class="grid" id="pluginGrid">
    {cards}
  </div>
  <footer>
    <p><strong>MCIS AllSkills Portal</strong> &mdash; {marketplace_name} marketplace v1.0.0</p>
    <p style="margin-top:6px;">Built for Apollo MCIS &middot; Maintained by Aayush Gopal &middot; Powered by <a href="https://claude.ai/code" target="_blank" rel="noopener">Claude Code</a></p>
  </footer>
</div>
<div class="detail-overlay" id="detailOverlay" onclick="if(event.target===this)closeDetail()">
  <div class="detail-panel" id="detailPanel"></div>
</div>
<script>
const pluginData = {{
{js_data}
}};
function filter(cat, btn) {{
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('.card').forEach(card => {{
    card.style.display = (cat === 'all' || card.dataset.category === cat) ? '' : 'none';
  }});
}}
function toClipboard(text) {{
  if (navigator.clipboard && window.isSecureContext) {{
    navigator.clipboard.writeText(text);
  }} else {{
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
  }}
}}
function copyCode(el) {{
  const text = el.innerText.replace('Copied!', '').trim();
  toClipboard(text);
  el.classList.add('copied');
  setTimeout(() => el.classList.remove('copied'), 1500);
}}
function installPlugin(name, btn) {{
  const cmd = `claude plugin install ${{name}}@{marketplace_name}`;
  toClipboard(cmd);
  btn.innerHTML = '&#10003; Copied';
  btn.classList.add('copied-btn');
  setTimeout(() => {{ btn.innerHTML = '&#8595; Install'; btn.classList.remove('copied-btn'); }}, 2000);
}}
function showDetail(name) {{
  const d = pluginData[name];
  if (!d) return;
  const panel = document.getElementById('detailPanel');
  panel.innerHTML = `
    <button class="detail-close" onclick="closeDetail()">&times;</button>
    <h2>${{d.title}}</h2>
    <div class="detail-desc">${{d.desc}}</div>
    <div class="detail-section"><h3>Features</h3><ul class="detail-features">${{d.features.map(f=>`<li>${{f}}</li>`).join('')}}</ul></div>
    <div class="detail-section"><h3>Install Command</h3><div class="code-block" onclick="copyCode(this)"><span class="copy-toast">Copied!</span><span class="cmd">${{d.install}}</span></div></div>
    <div class="detail-section"><h3>Invoke in Claude Code</h3><div class="code-block" onclick="copyCode(this)"><span class="copy-toast">Copied!</span><span class="cmd">${{d.invoke}}</span></div></div>
    <div class="detail-section"><h3>Requirements</h3><p style="color:var(--text-dim);font-size:0.9rem;">${{d.requires}}</p></div>
  `;
  document.getElementById('detailOverlay').classList.add('open');
}}
function closeDetail() {{ document.getElementById('detailOverlay').classList.remove('open'); }}
document.addEventListener('keydown', e => {{ if (e.key === 'Escape') closeDetail(); }});
</script>
</body>
</html>"""

    INDEX_HTML.write_text(html, encoding="utf-8")
    print(f"  Regenerated {INDEX_HTML.relative_to(ROOT)}")


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return

    cmd = sys.argv[1].lower()

    if cmd == "list":
        cmd_list()
    elif cmd == "add":
        if len(sys.argv) < 3:
            print("  Usage: python manage.py add <name> <md_file>")
            print("         python manage.py add <name> --blank")
            return
        name = sys.argv[2]
        if len(sys.argv) > 3 and sys.argv[3] == "--blank":
            cmd_add(name, blank=True)
        elif len(sys.argv) > 3:
            cmd_add(name, md_file=sys.argv[3])
        else:
            print("  ERROR: Provide an .md file path or --blank")
    elif cmd == "remove":
        if len(sys.argv) < 3:
            print("  Usage: python manage.py remove <name>")
            return
        cmd_remove(sys.argv[2])
    elif cmd == "import-all":
        cmd_import_all()
    elif cmd == "sync":
        cmd_sync()
    elif cmd == "install":
        if len(sys.argv) > 2 and sys.argv[2] == "--all":
            cmd_install(install_all=True)
        elif len(sys.argv) > 2:
            cmd_install(name=sys.argv[2])
        else:
            print("  Usage: python manage.py install <name>")
            print("         python manage.py install --all")
    else:
        print(f"  Unknown command: {cmd}")
        print(__doc__)

if __name__ == "__main__":
    main()
