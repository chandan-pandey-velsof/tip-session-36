import requests
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt


# ---------------------------------------------------------------------------
# TIP API Proxy — keeps the API token server-side; browser calls /tip-api/...
# ---------------------------------------------------------------------------
@csrf_exempt
def tip_api_proxy(request, path):
    """Forward any request to the real TIP API, injecting the API key header."""
    tip_url = f"{settings.TIP_API_URL}/{path}"

    query_string = request.META.get("QUERY_STRING", "")
    if query_string:
        tip_url = f"{tip_url}?{query_string}"

    headers = {
        "x-api-key": settings.TIP_API_TOKEN,
        "Content-Type": "application/json",
    }

    try:
        if request.method == "GET":
            resp = requests.get(tip_url, headers=headers, timeout=30)
        elif request.method == "POST":
            resp = requests.post(tip_url, headers=headers, data=request.body, timeout=30)
        else:
            resp = requests.request(
                request.method, tip_url, headers=headers,
                data=request.body, timeout=30,
            )
        return HttpResponse(
            resp.content,
            status=resp.status_code,
            content_type=resp.headers.get("Content-Type", "application/json"),
        )
    except requests.exceptions.RequestException as exc:
        return JsonResponse(
            {"status": False, "message": f"Proxy error: {exc}"}, status=502
        )


# ---------------------------------------------------------------------------
# Main page
# ---------------------------------------------------------------------------
def index(request):
    """Examiner search page — live suggestions + key stats + examiner details."""

    # Split the JS regex literal so Python never sees a bare \s escape.
    JS_SPLIT_REGEX = r"/[\s" + r",]+/"   # produces /[\s,]+/ in the output

    html = """<!DOCTYPE html>
<html lang='en'>
<head>
  <meta charset='UTF-8' />
  <meta name='viewport' content='width=device-width, initial-scale=1.0' />
  <title>Examiner Lookup \u2014 TriangleIP</title>
  <link rel='stylesheet' href='/static/tip_design.css' />
  <style>
    .tip-autocomplete-wrap { position: relative; flex: 1 1 320px; }
    #suggest-list {
      position: absolute; top: calc(100% + 4px); left: 0; right: 0;
      background: #fff;
      border: 1px solid var(--tip-border, #e2e8f0);
      border-radius: 8px;
      box-shadow: 0 8px 24px rgba(0,0,0,.10);
      z-index: 999; max-height: 260px; overflow-y: auto; display: none;
    }
    #suggest-list li {
      list-style: none; padding: 10px 16px; cursor: pointer;
      font-size: .9rem;
      border-bottom: 1px solid var(--tip-border, #f0f4f8);
      transition: background .15s;
    }
    #suggest-list li:last-child { border-bottom: none; }
    #suggest-list li:hover, #suggest-list li.active {
      background: var(--tip-primary-light, #eef4ff);
    }
    .tip-stats-row {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 16px; margin-top: 0;
    }
    .stat-card { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; }
    .stat-label {
      font-size: .78rem; font-weight: 600; letter-spacing: .04em;
      text-transform: uppercase; color: var(--tip-text-secondary, #64748b);
    }
    .stat-value {
      font-size: 2rem; font-weight: 700;
      color: var(--tip-primary, #2563eb); line-height: 1;
    }
    .stat-sub { font-size: .8rem; color: var(--tip-text-secondary, #64748b); }
    .profile-header {
      display: flex; align-items: center; gap: 18px;
      flex-wrap: wrap; margin-bottom: 8px;
    }
    .profile-avatar {
      width: 56px; height: 56px; border-radius: 50%;
      background: var(--tip-primary, #2563eb); color: #fff;
      display: flex; align-items: center; justify-content: center;
      font-size: 1.5rem; font-weight: 700; flex-shrink: 0;
    }
    .profile-name {
      font-size: 1.25rem; font-weight: 700;
      color: var(--tip-text, #0f172a); text-transform: capitalize;
    }
    .profile-meta { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
    .search-row { display: flex; gap: 12px; flex-wrap: wrap; align-items: flex-start; }
    .tip-input {
      width: 100%; padding: 10px 14px;
      border: 1px solid var(--tip-border, #e2e8f0);
      border-radius: 8px; font-size: .95rem; font-family: inherit;
      outline: none; transition: border-color .2s; box-sizing: border-box;
    }
    .tip-input:focus { border-color: var(--tip-primary, #2563eb); }
    #result-section { margin-top: 24px; }
    #error-card  { display: none; }
    #empty-state {
      display: none; text-align: center; padding: 32px 0;
      color: var(--tip-text-secondary, #64748b);
    }
    #loading-overlay {
      display: none; align-items: center; gap: 10px; padding: 24px 0;
      color: var(--tip-text-secondary, #64748b); font-size: .95rem;
    }
    .spinner {
      width: 22px; height: 22px;
      border: 3px solid var(--tip-border, #e2e8f0);
      border-top-color: var(--tip-primary, #2563eb);
      border-radius: 50%;
      animation: spin .7s linear infinite; flex-shrink: 0;
    }
    @keyframes spin { to { transform: rotate(360deg); } }

    /* ── Examiner Details card ── */
    .detail-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 0;
    }
    .detail-cell {
      padding: 16px 20px;
      border-right: 1px solid var(--tip-border, #e2e8f0);
      border-bottom: 1px solid var(--tip-border, #e2e8f0);
    }
    .detail-cell:last-child { border-right: none; }
    .detail-cell-label {
      font-size: .73rem; font-weight: 700; letter-spacing: .06em;
      text-transform: uppercase; color: var(--tip-text-secondary, #64748b);
      margin-bottom: 6px;
    }
    .detail-cell-value {
      font-size: 1rem; font-weight: 600;
      color: var(--tip-text, #0f172a); text-transform: capitalize;
      line-height: 1.3;
    }
    .detail-cell-value.no-cap { text-transform: none; }
    .detail-cell-value.accent { color: var(--tip-primary, #2563eb); }
    .detail-card-title {
      font-weight: 700; font-size: 1rem; margin: 0 0 0;
      display: flex; align-items: center; gap: 10px;
      padding: 16px 20px;
      border-bottom: 1px solid var(--tip-border, #e2e8f0);
    }
    .detail-card-title svg { flex-shrink: 0; color: var(--tip-primary, #2563eb); }
    .detail-card-wrap {
      border: 1px solid var(--tip-border, #e2e8f0);
      border-radius: 12px; overflow: hidden;
      background: #fff; margin-top: 16px;
    }
    .detail-gau-list { display: flex; flex-wrap: wrap; gap: 6px; }

    /* Contact Details */
    .contact-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 20px;
    }
    .contact-item { display: flex; flex-direction: column; gap: 4px; }
    .contact-item-label {
      font-size: .75rem; font-weight: 600; letter-spacing: .05em;
      text-transform: uppercase; color: var(--tip-text-secondary, #64748b);
    }
    .contact-item-value {
      font-size: .95rem; font-weight: 500;
      color: var(--tip-text, #0f172a); text-transform: capitalize;
    }
    .contact-item-value.no-cap { text-transform: none; }
    .contact-divider {
      border: none; border-top: 1px solid var(--tip-border, #e2e8f0);
      margin: 16px 0;
    }
    .contact-section-title {
      font-weight: 700; font-size: 1rem; margin: 0 0 16px;
      display: flex; align-items: center; gap: 10px;
    }
    .contact-section-title svg { flex-shrink: 0; color: var(--tip-primary, #2563eb); }

    /* Diagnostics */
    details.diag-wrap summary {
      cursor: pointer; font-weight: 600; font-size: .88rem;
      color: var(--tip-text-secondary, #64748b); user-select: none;
    }
    .diag-table { width: 100%; border-collapse: collapse; font-size: .82rem; margin-top: 10px; }
    .diag-table th, .diag-table td {
      text-align: left; padding: 6px 10px;
      border-bottom: 1px solid var(--tip-border, #e2e8f0); vertical-align: top;
    }
    .diag-table th { font-weight: 600; color: var(--tip-text-secondary, #64748b); }
    .diag-mono {
      font-family: 'Courier New', monospace; font-size: .8rem; word-break: break-all;
    }
  </style>
</head>
<body>
<nav class='tip-navbar'>
  <a class='tip-navbar-brand' href='/'>TriangleIP</a>
</nav>

<div class='tip-page'>
  <h1 class='tip-page-title'>Examiner Lookup</h1>
  <p style='color:var(--tip-text-secondary);margin-top:-8px;margin-bottom:24px;'>
    Search a USPTO patent examiner by name to instantly view their key prosecution statistics and profile details.
  </p>

  <!-- Search card -->
  <div class='tip-card'>
    <div class='search-row'>
      <div class='tip-autocomplete-wrap'>
        <input id='examiner-input' class='tip-input' type='text'
               placeholder='Start typing an examiner name\u2026'
               autocomplete='off' aria-label='Examiner name' />
        <ul id='suggest-list' role='listbox' aria-label='Suggestions'></ul>
      </div>
      <button class='tip-btn tip-btn-primary' id='search-btn' onclick='doSearch()'>
        Search
      </button>
    </div>
  </div>

  <!-- Loading -->
  <div id='loading-overlay'>
    <div class='spinner'></div>
    <span>Loading examiner data\u2026</span>
  </div>

  <!-- Error card -->
  <div class='tip-card' id='error-card'
       style='border-left:4px solid var(--tip-error,#ef4444);'>
    <p style='margin:0;font-weight:600;color:var(--tip-error,#ef4444);'>\u26a0 Error</p>
    <p id='error-msg' style='margin:6px 0 0;font-size:.9rem;color:var(--tip-text-secondary);'></p>
  </div>

  <!-- Empty state -->
  <div id='empty-state'>
    <svg width='48' height='48' fill='none' stroke='currentColor' stroke-width='1.5'
         viewBox='0 0 24 24' style='margin:0 auto 12px;display:block;opacity:.4;'>
      <circle cx='11' cy='11' r='8'/><path d='m21 21-4.35-4.35'/>
    </svg>
    <p>No results found for that examiner. Please try a different name.</p>
  </div>

  <!-- Results section -->
  <div id='result-section' style='display:none;'>

    <!-- Profile header -->
    <div class='tip-card' id='profile-card'>
      <div class='profile-header'>
        <div class='profile-avatar' id='avatar-initials'>?</div>
        <div>
          <div class='profile-name' id='profile-name'>\u2014</div>
          <div class='profile-meta' id='profile-meta'></div>
        </div>
      </div>
    </div>

    <!-- ═══════════════════════════════════════════════════════════════ -->
    <!-- EXAMINER DETAILS CARD                                           -->
    <!-- ═══════════════════════════════════════════════════════════════ -->
    <div class='detail-card-wrap' id='examiner-detail-card'>
      <div class='detail-card-title'>
        <svg width='18' height='18' fill='none' stroke='currentColor' stroke-width='1.8'
             viewBox='0 0 24 24'>
          <rect x='3' y='4' width='18' height='18' rx='2' ry='2'/>
          <line x1='16' y1='2' x2='16' y2='6'/><line x1='8' y1='2' x2='8' y2='6'/>
          <line x1='3' y1='10' x2='21' y2='10'/>
        </svg>
        Examiner Details
      </div>
      <div class='detail-grid'>
        <div class='detail-cell'>
          <div class='detail-cell-label'>Full Name</div>
          <div class='detail-cell-value' id='det-name'>\u2014</div>
        </div>
        <div class='detail-cell'>
          <div class='detail-cell-label'>Experience</div>
          <div class='detail-cell-value accent' id='det-experience'>\u2014</div>
        </div>
        <div class='detail-cell'>
          <div class='detail-cell-label'>Technology Center</div>
          <div class='detail-cell-value no-cap' id='det-tc'>\u2014</div>
        </div>
        <div class='detail-cell'>
          <div class='detail-cell-label'>Group Art Unit(s)</div>
          <div class='detail-cell-value no-cap' id='det-gau'>\u2014</div>
        </div>
        <div class='detail-cell'>
          <div class='detail-cell-label'>Total Applications</div>
          <div class='detail-cell-value accent' id='det-total'>\u2014</div>
        </div>
        <div class='detail-cell'>
          <div class='detail-cell-label'>Granted</div>
          <div class='detail-cell-value accent' id='det-granted'>\u2014</div>
        </div>
        <div class='detail-cell'>
          <div class='detail-cell-label'>Grant Rate</div>
          <div class='detail-cell-value accent' id='det-grant-rate'>\u2014</div>
        </div>
        <div class='detail-cell' style='border-right:none;'>
          <div class='detail-cell-label'>Active Application Range</div>
          <div class='detail-cell-value no-cap' id='det-app-range'>\u2014</div>
        </div>
      </div>
    </div>
    <!-- ═══════════════════════════════════════════════════════════════ -->

    <!-- Key stats -->
    <div class='tip-card' style='margin-top:16px;'>
      <p style='font-weight:700;font-size:1rem;margin:0 0 16px;'>Key Statistics</p>
      <div class='tip-stats-row'>
        <div class='stat-card'>
          <span class='stat-label'>Total Applications</span>
          <span class='stat-value' id='stat-total'>\u2014</span>
          <span class='stat-sub'   id='stat-app-range'></span>
        </div>
        <div class='stat-card'>
          <span class='stat-label'>Grant Rate</span>
          <span class='stat-value' id='stat-grant-rate'>\u2014</span>
          <span class='stat-sub'   id='stat-granted-of'></span>
        </div>
        <div class='stat-card'>
          <span class='stat-label'>Avg Pendency</span>
          <span class='stat-value' id='stat-pendency'>\u2014</span>
          <span class='stat-sub'   id='stat-pendency-range'></span>
        </div>
        <div class='stat-card'>
          <span class='stat-label'>Avg Office Actions</span>
          <span class='stat-value' id='stat-avg-oa'>\u2014</span>
          <span class='stat-sub'   id='stat-oa-range'></span>
        </div>
      </div>
    </div>

    <!-- Contact Details -->
    <div class='tip-card' style='margin-top:16px;' id='contact-card'>
      <p class='contact-section-title'>
        <svg width='18' height='18' fill='none' stroke='currentColor' stroke-width='1.8'
             viewBox='0 0 24 24'>
          <path d='M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2'/>
          <circle cx='12' cy='7' r='4'/>
        </svg>
        Examiner Contact Details
      </p>
      <div class='contact-grid'>
        <div class='contact-item'>
          <span class='contact-item-label'>Full Name</span>
          <span class='contact-item-value' id='contact-name'>\u2014</span>
        </div>
        <div class='contact-item'>
          <span class='contact-item-label'>Group Art Unit(s)</span>
          <span class='contact-item-value no-cap' id='contact-gau'>\u2014</span>
        </div>
        <div class='contact-item'>
          <span class='contact-item-label'>Technology Center</span>
          <span class='contact-item-value no-cap' id='contact-tc'>\u2014</span>
        </div>
        <div class='contact-item'>
          <span class='contact-item-label'>Years of Experience</span>
          <span class='contact-item-value no-cap' id='contact-experience'>\u2014</span>
        </div>
        <div class='contact-item'>
          <span class='contact-item-label'>Active Application Range</span>
          <span class='contact-item-value no-cap' id='contact-app-range'>\u2014</span>
        </div>
        <div class='contact-item'>
          <span class='contact-item-label'>USPTO Email</span>
          <span class='contact-item-value no-cap' id='contact-email'>\u2014</span>
        </div>
      </div>
      <hr class='contact-divider' />
      <p style='font-size:.82rem;color:var(--tip-text-secondary);margin:0;'>
        <strong>Note:</strong> USPTO examiner contact information is publicly available via
        the Patent Center portal. Email addresses are derived using the standard USPTO format
        <em>firstname.lastname@uspto.gov</em>.
      </p>
    </div>

    <!-- Pendency / OA detail table -->
    <div class='tip-card' style='margin-top:16px;'>
      <p style='font-weight:700;font-size:1rem;margin:0 0 14px;'>Pendency &amp; Office Action Detail</p>
      <div class='tip-table-wrap'>
        <table class='tip-table'>
          <thead>
            <tr>
              <th>Metric</th>
              <th>Shortest / Min</th>
              <th>Average</th>
              <th>Longest / Max</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Pendency</td>
              <td id='dt-pend-short'>\u2014</td>
              <td id='dt-pend-avg'>\u2014</td>
              <td id='dt-pend-long'>\u2014</td>
            </tr>
            <tr>
              <td>Office Actions</td>
              <td id='dt-oa-min'>\u2014</td>
              <td id='dt-oa-avg'>\u2014</td>
              <td id='dt-oa-max'>\u2014</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

  </div><!-- /#result-section -->

  <!-- Diagnostics panel -->
  <div class='tip-card' style='margin-top:32px;' id='diag-card'>
    <details class='diag-wrap'>
      <summary>Diagnostics</summary>

      <div style='margin-top:14px;'>
        <p style='font-weight:600;font-size:.85rem;margin:0 0 4px;'>User Request</p>
        <p class='diag-mono'
           style='background:var(--tip-bg-subtle,#f8fafc);padding:8px 12px;border-radius:6px;margin:0;'>
          Build me a page to search a patent examiner by name with live suggestions,
          then show their key stats \u2014 total applications, grant rate, average pendency,
          and average office actions. Also show the examiner details card.
        </p>
      </div>

      <div style='margin-top:14px;'>
        <p style='font-weight:600;font-size:.85rem;margin:0 0 8px;'>API Calls Made</p>
        <table class='diag-table'>
          <thead><tr><th>#</th><th>Method</th><th>Endpoint</th><th>Input Parameters</th></tr></thead>
          <tbody id='diag-calls'>
            <tr><td colspan='4' style='color:var(--tip-text-secondary);'>No calls yet \u2014 search first.</td></tr>
          </tbody>
        </table>
      </div>

      <div style='margin-top:14px;'>
        <p style='font-weight:600;font-size:.85rem;margin:0 0 8px;'>Output Fields Received</p>
        <table class='diag-table'>
          <thead><tr><th>JSON Path</th><th>Value</th></tr></thead>
          <tbody id='diag-outputs'>
            <tr><td colspan='2' style='color:var(--tip-text-secondary);'>No data yet.</td></tr>
          </tbody>
        </table>
      </div>

      <div style='margin-top:14px;'>
        <p style='font-weight:600;font-size:.85rem;margin:0 0 8px;'>Field Mapping</p>
        <table class='diag-table'>
          <thead><tr><th>Response Field</th><th>UI Element</th></tr></thead>
          <tbody>
            <tr><td class='diag-mono'>data.ex_rule.profile.name</td><td>Profile header, Examiner Details \u2013 Full Name, Contact \u2013 Full Name</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.profile.experience</td><td>Profile header tag, Examiner Details \u2013 Experience, Contact \u2013 Years of Experience</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.profile.gau</td><td>Profile header GAU tags, Examiner Details \u2013 Group Art Unit(s), Contact \u2013 Group Art Unit(s)</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.profile.gau (first 2 digits)</td><td>Examiner Details \u2013 Technology Center, Contact \u2013 Technology Center (derived)</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.profile.total</td><td>Examiner Details \u2013 Total Applications, Key Stats \u2013 Total Applications card</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.profile.granted</td><td>Examiner Details \u2013 Granted, Key Stats \u2013 Grant Rate sub-label</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.profile.grant_rate_text</td><td>Examiner Details \u2013 Grant Rate, Key Stats \u2013 Grant Rate card (% appended)</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.profile.app_range</td><td>Examiner Details \u2013 Active Application Range, Key Stats \u2013 Total Applications sub-label, Contact \u2013 Active Application Range</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.pendency.average</td><td>Key Stats \u2013 Avg Pendency card</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.pendency.shortest</td><td>Pendency detail table \u2013 Shortest</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.pendency.longest</td><td>Pendency detail table \u2013 Longest</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.oa.average_oa</td><td>Key Stats \u2013 Avg Office Actions card</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.oa.least_oa</td><td>OA detail table \u2013 Min</td></tr>
            <tr><td class='diag-mono'>data.ex_rule.oa.most_oa</td><td>OA detail table \u2013 Max</td></tr>
            <tr><td class='diag-mono'>derived: USPTO Email</td><td>Contact \u2013 USPTO Email (firstname.lastname@uspto.gov)</td></tr>
          </tbody>
        </table>
      </div>

    </details>
  </div><!-- /#diag-card -->

</div><!-- /.tip-page -->

<script>
// ── Utility ──────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');

let suggestDebounce = null;
let currentSuggestions = [];
let activeIdx = -1;

// ── Autocomplete ─────────────────────────────────────────────────────
const input = $('examiner-input');
const suggestList = $('suggest-list');

input.addEventListener('input', () => {
  clearTimeout(suggestDebounce);
  const q = input.value.trim();
  if (q.length < 2) { hideSuggestions(); return; }
  suggestDebounce = setTimeout(() => fetchSuggestions(q), 220);
});

input.addEventListener('keydown', e => {
  const items = suggestList.querySelectorAll('li');
  if (!items.length) { if (e.key === 'Enter') doSearch(); return; }
  if (e.key === 'ArrowDown') {
    e.preventDefault();
    activeIdx = Math.min(activeIdx + 1, items.length - 1);
    highlightItem(items);
  } else if (e.key === 'ArrowUp') {
    e.preventDefault();
    activeIdx = Math.max(activeIdx - 1, 0);
    highlightItem(items);
  } else if (e.key === 'Enter') {
    e.preventDefault();
    if (activeIdx >= 0 && activeIdx < items.length) items[activeIdx].click();
    else doSearch();
  } else if (e.key === 'Escape') {
    hideSuggestions();
  }
});

document.addEventListener('click', e => {
  if (!e.target.closest('.tip-autocomplete-wrap')) hideSuggestions();
});

function highlightItem(items) {
  items.forEach((li, i) => li.classList.toggle('active', i === activeIdx));
  if (activeIdx >= 0) items[activeIdx].scrollIntoView({ block: 'nearest' });
}

async function fetchSuggestions(q) {
  try {
    const resp = await fetch('/tip-api/v1/examiner/suggest?q=' + encodeURIComponent(q));
    const json = await resp.json();
    if (!json.status || !Array.isArray(json.data)) { hideSuggestions(); return; }
    currentSuggestions = json.data;
    renderSuggestions(json.data);
  } catch (err) { hideSuggestions(); }
}

function renderSuggestions(items) {
  activeIdx = -1;
  if (!items.length) { hideSuggestions(); return; }
  suggestList.innerHTML = items.map((s, i) =>
    '<li role="option" data-idx="' + i + '">' + esc(s.text) + '</li>'
  ).join('');
  suggestList.querySelectorAll('li').forEach(li => {
    li.addEventListener('mousedown', e => {
      e.preventDefault();
      const name = currentSuggestions[+li.dataset.idx].text;
      input.value = name;
      hideSuggestions();
      doSearch(name);
    });
  });
  suggestList.style.display = 'block';
}

function hideSuggestions() {
  suggestList.style.display = 'none';
  suggestList.innerHTML = '';
  activeIdx = -1;
}

// ── Main search ───────────────────────────────────────────────────────
async function doSearch(nameArg) {
  hideSuggestions();
  const examinerName = (nameArg || input.value).trim();
  if (!examinerName) return;

  setLoading(true);
  hideAll();
  appendDiagCall(1, 'POST', '/tip-api/v1/examiner/overview',
    JSON.stringify({ examiner_name: examinerName }));

  try {
    const resp = await fetch('/tip-api/v1/examiner/overview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ examiner_name: examinerName }),
    });
    const json = await resp.json();
    setLoading(false);

    if (!json.status) {
      showError(json.message || 'The API returned an error. Please try again.');
      return;
    }
    const rule = json.data && json.data.ex_rule;
    if (!rule) { showEmpty(); return; }

    renderProfile(rule, examinerName);
    renderExaminerDetails(rule);
    renderStats(rule);
    renderContact(rule);
    renderDetail(rule);
    updateDiagOutputs(rule);
    $('result-section').style.display = 'block';

  } catch (err) {
    setLoading(false);
    showError('Network error: ' + err.message);
  }
}

// ── Render helpers ────────────────────────────────────────────────────
""" + (
        "function renderProfile(rule, fallbackName) {\n"
        "  const profile = rule.profile || {};\n"
        "  const name = profile.name || fallbackName || '\u2014';\n"
        "  const initials = name.split(" + JS_SPLIT_REGEX + ").filter(Boolean)\n"
        "    .slice(0, 2).map(w => w[0].toUpperCase()).join('');\n"
        "  $('avatar-initials').textContent = initials || '?';\n"
        "  $('profile-name').textContent = name;\n"
        "  const meta = $('profile-meta');\n"
        "  meta.innerHTML = '';\n"
        "  if (profile.experience !== undefined && profile.experience !== null) {\n"
        "    meta.innerHTML += '<span class=\"tip-tag tip-tag-primary\">'\n"
        "      + esc(profile.experience) + ' yrs experience</span>';\n"
        "  }\n"
        "  if (profile.gau) {\n"
        "    String(profile.gau).split(',').map(g => g.trim()).filter(Boolean).forEach(g => {\n"
        "      meta.innerHTML += '<span class=\"tip-tag tip-tag-default\">GAU ' + esc(g) + '</span>';\n"
        "    });\n"
        "  }\n"
        "}\n"
    ) + """
// ── Examiner Details Card renderer ───────────────────────────────────
function renderExaminerDetails(rule) {
  const profile = rule.profile || {};

  // Full Name
  $('det-name').textContent = profile.name || '\u2014';

  // Experience
  if (profile.experience !== undefined && profile.experience !== null) {
    const yrs = Number(profile.experience);
    $('det-experience').textContent = yrs + ' year' + (yrs === 1 ? '' : 's');
  } else {
    $('det-experience').textContent = '\u2014';
  }

  // Technology Center — first 2 digits of first GAU + "00"
  if (profile.gau) {
    const firstGau = String(profile.gau).split(',')[0].trim();
    $('det-tc').textContent = firstGau.length >= 2
      ? 'TC ' + firstGau.slice(0, 2) + '00'
      : '\u2014';
  } else {
    $('det-tc').textContent = '\u2014';
  }

  // Group Art Unit(s) — render each as a tag
  const gauEl = $('det-gau');
  if (profile.gau) {
    const gauList = String(profile.gau).split(',').map(g => g.trim()).filter(Boolean);
    gauEl.innerHTML = '<div class="detail-gau-list">'
      + gauList.map(g => '<span class="tip-tag tip-tag-default">' + esc(g) + '</span>').join('')
      + '</div>';
  } else {
    gauEl.textContent = '\u2014';
  }

  // Total Applications
  $('det-total').textContent =
    profile.total !== undefined
      ? Number(profile.total).toLocaleString()
      : '\u2014';

  // Granted
  $('det-granted').textContent =
    profile.granted !== undefined
      ? Number(profile.granted).toLocaleString()
      : '\u2014';

  // Grant Rate
  $('det-grant-rate').textContent =
    profile.grant_rate_text !== undefined
      ? profile.grant_rate_text + '%'
      : '\u2014';

  // Active Application Range
  $('det-app-range').textContent = profile.app_range || '\u2014';
}

function renderStats(rule) {
  const profile  = rule.profile  || {};
  const pendency = rule.pendency || {};
  const oa       = rule.oa       || {};

  $('stat-total').textContent =
    profile.total !== undefined ? Number(profile.total).toLocaleString() : '\u2014';
  $('stat-app-range').textContent =
    profile.app_range ? 'Range: ' + profile.app_range : '';

  $('stat-grant-rate').textContent =
    profile.grant_rate_text !== undefined ? profile.grant_rate_text + '%' : '\u2014';
  $('stat-granted-of').textContent =
    (profile.granted !== undefined && profile.total !== undefined)
      ? Number(profile.granted).toLocaleString() + ' granted of '
        + Number(profile.total).toLocaleString()
      : '';

  $('stat-pendency').textContent = pendency.average || '\u2014';
  $('stat-pendency-range').textContent =
    (pendency.shortest && pendency.longest)
      ? pendency.shortest + ' \u2013 ' + pendency.longest : '';

  $('stat-avg-oa').textContent =
    oa.average_oa !== undefined ? oa.average_oa : '\u2014';
  $('stat-oa-range').textContent =
    (oa.least_oa !== undefined && oa.most_oa !== undefined)
      ? 'Min ' + oa.least_oa + ' / Max ' + oa.most_oa : '';
}

// ── Contact Details renderer ──────────────────────────────────────────
function renderContact(rule) {
  const profile = rule.profile || {};

  const rawName = profile.name || '\u2014';
  $('contact-name').textContent = rawName;
  $('contact-gau').textContent = profile.gau ? String(profile.gau) : '\u2014';

  if (profile.gau) {
    const firstGau = String(profile.gau).split(',')[0].trim();
    $('contact-tc').textContent = firstGau.length >= 2
      ? 'TC ' + firstGau.slice(0, 2) + '00' : '\u2014';
  } else {
    $('contact-tc').textContent = '\u2014';
  }

  if (profile.experience !== undefined && profile.experience !== null) {
    const yrs = Number(profile.experience);
    $('contact-experience').textContent = yrs + ' year' + (yrs === 1 ? '' : 's');
  } else {
    $('contact-experience').textContent = '\u2014';
  }

  $('contact-app-range').textContent = profile.app_range || '\u2014';

  const emailEl = $('contact-email');
  const derived = deriveUsptoEmail(rawName);
  if (derived) {
    emailEl.innerHTML =
      '<a href="mailto:' + esc(derived) + '" '
      + 'style="color:var(--tip-primary,#2563eb);text-decoration:none;">'
      + esc(derived) + '</a>';
  } else {
    emailEl.textContent = '\u2014';
  }
}

/**
 * Derive a USPTO email from an examiner name.
 * Handles 'last, first [middle]' and 'first [middle] last' formats.
 */
function deriveUsptoEmail(name) {
  if (!name || name === '\u2014') return null;
  const clean = name.trim().toLowerCase();
  let first = '', last = '';
  if (clean.includes(',')) {
    const parts = clean.split(',');
    last  = parts[0].trim();
    first = (parts[1] || '').trim().split(/\\s+/)[0];
  } else {
    const parts = clean.split(/\\s+/);
    first = parts[0];
    last  = parts[parts.length - 1];
  }
  const sanitize = s => s.replace(/[^a-z0-9]/g, '');
  first = sanitize(first);
  last  = sanitize(last);
  if (!first || !last) return null;
  return first + '.' + last + '@uspto.gov';
}

function renderDetail(rule) {
  const pendency = rule.pendency || {};
  const oa       = rule.oa       || {};
  $('dt-pend-short').textContent = pendency.shortest || '\u2014';
  $('dt-pend-avg').textContent   = pendency.average  || '\u2014';
  $('dt-pend-long').textContent  = pendency.longest  || '\u2014';
  $('dt-oa-min').textContent = oa.least_oa   !== undefined ? oa.least_oa   : '\u2014';
  $('dt-oa-avg').textContent = oa.average_oa !== undefined ? oa.average_oa : '\u2014';
  $('dt-oa-max').textContent = oa.most_oa    !== undefined ? oa.most_oa    : '\u2014';
}

// ── Diagnostics ──────────────────────────────────────────────────────
function appendDiagCall(num, method, path, inp) {
  const tbody = $('diag-calls');
  if (tbody.querySelector('td[colspan]')) tbody.innerHTML = '';
  const tr = document.createElement('tr');
  tr.innerHTML =
    '<td>' + esc(num) + '</td>'
    + '<td><span class="tip-tag tip-tag-primary">' + esc(method) + '</span></td>'
    + '<td class="diag-mono">' + esc(path) + '</td>'
    + '<td class="diag-mono">' + esc(inp)  + '</td>';
  tbody.appendChild(tr);
}

function updateDiagOutputs(rule) {
  const profile  = rule.profile  || {};
  const pendency = rule.pendency || {};
  const oa       = rule.oa       || {};

  const derivedEmail = deriveUsptoEmail(profile.name || '');
  const firstGau = profile.gau ? String(profile.gau).split(',')[0].trim() : null;
  const derivedTc = firstGau && firstGau.length >= 2
    ? 'TC ' + firstGau.slice(0, 2) + '00' : undefined;

  const rows = [
    ['data.ex_rule.profile.name',            profile.name],
    ['data.ex_rule.profile.experience',      profile.experience],
    ['data.ex_rule.profile.gau',             profile.gau],
    ['data.ex_rule.profile.total',           profile.total],
    ['data.ex_rule.profile.granted',         profile.granted],
    ['data.ex_rule.profile.app_range',       profile.app_range],
    ['data.ex_rule.profile.grant_rate_text', profile.grant_rate_text],
    ['data.ex_rule.pendency.shortest',       pendency.shortest],
    ['data.ex_rule.pendency.average',        pendency.average],
    ['data.ex_rule.pendency.longest',        pendency.longest],
    ['data.ex_rule.oa.least_oa',             oa.least_oa],
    ['data.ex_rule.oa.average_oa',           oa.average_oa],
    ['data.ex_rule.oa.most_oa',              oa.most_oa],
    ['derived: Technology Center',           derivedTc],
    ['derived: USPTO Email',                 derivedEmail],
  ];
  const tbody = $('diag-outputs');
  tbody.innerHTML = rows.map(([p, v]) =>
    '<tr><td class="diag-mono">' + esc(p) + '</td><td class="diag-mono">'
    + (v !== undefined && v !== null
        ? esc(v)
        : '<span style="opacity:.45">undefined</span>')
    + '</td></tr>'
  ).join('');
}

// ── UI state ──────────────────────────────────────────────────────────
function setLoading(on) {
  $('loading-overlay').style.display = on ? 'flex' : 'none';
}
function hideAll() {
  $('error-card').style.display    = 'none';
  $('empty-state').style.display   = 'none';
  $('result-section').style.display = 'none';
}
function showError(msg) {
  $('error-msg').textContent = msg;
  $('error-card').style.display = 'block';
}
function showEmpty() { $('empty-state').style.display = 'block'; }
</script>
</body>
</html>
"""

    return HttpResponse(html, content_type="text/html")
