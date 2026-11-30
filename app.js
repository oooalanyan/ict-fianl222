// ============================================================================
// app.js - Frontend Controller
// Handles event binding and Fetch API communication with the backend.
// Tournament logic, binary_search(), and bracket HTML are handled in Python.
// ============================================================================

let activeSearchedPlayerId = null;
let activeSearchQuery = '';

function escapeHtml(text) {
  return String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function populatePlayerAutocomplete(players) {
  const list = Array.isArray(players) ? players : [];
  const datalist = document.getElementById('player-name-list');
  if (datalist) {
    datalist.innerHTML = list
      .map((p) => `<option value="${escapeHtml(p.name)}">#${p.player_id} (${escapeHtml(p.school)})</option>`)
      .join('');
  }
}

function highlightPlayerInBracket(playerId, shouldScroll = false) {
  document.querySelectorAll('#bracket .p-btn.search-highlight').forEach((el) => {
    el.classList.remove('search-highlight');
  });

  if (playerId === null || playerId === undefined) {
    return;
  }

  const matches = document.querySelectorAll(`#bracket .p-btn[data-player-id="${playerId}"]`);
  matches.forEach((el) => el.classList.add('search-highlight'));

  if (shouldScroll && matches.length > 0) {
    const latestBtn = matches[matches.length - 1];
    latestBtn.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'center' });
  }
}

function renderSearchResult(data) {
  const resultsEl = document.getElementById('search-results');
  if (!resultsEl) {
    return;
  }

  resultsEl.hidden = false;

  if (!data || !data.ok) {
    activeSearchedPlayerId = null;
    highlightPlayerInBracket(null);
    resultsEl.innerHTML = `<p><b>${escapeHtml(data?.error || 'Search failed.')}</b></p>`;
    return;
  }

  if (!data.found || !data.player) {
    activeSearchedPlayerId = null;
    highlightPlayerInBracket(null);

    const suggestions = Array.isArray(data.suggestions) ? data.suggestions : [];
    const suggestionHtml =
      suggestions.length > 0
        ? `<p>Matches: ${suggestions
            .map(
              (s) =>
                `<button type="button" class="suggest-btn" data-name="${escapeHtml(s.name)}">${escapeHtml(s.name)} (#${s.player_id})</button>`
            )
            .join(' ')}</p>`
        : '';

    resultsEl.innerHTML = `
      <p><b>Player not found:</b> ${escapeHtml(data.query)}</p>
      ${suggestionHtml}
    `;

    resultsEl.querySelectorAll('.suggest-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const name = btn.getAttribute('data-name') || '';
        document.getElementById('search-input').value = name;
        runBinarySearch(name);
      });
    });
    return;
  }

  const p = data.player;
  const st = data.tournament_status || {};
  const opp = st.opponent || {};
  activeSearchedPlayerId = p.player_id;
  activeSearchQuery = p.name;

  const seedTag = p.is_seed ? ' [SEED]' : '';
  const byeNote = st.had_bye ? ' (Round 1 [BYE])' : '';

  const oppBtnHtml =
    opp.player_id !== null && opp.player_id !== undefined
      ? ` <button type="button" class="opp-link-btn" data-opp-name="${escapeHtml(opp.name)}">Search Opponent</button>`
      : '';

  resultsEl.innerHTML = `
    <p>
      <b>Player:</b> #${p.player_id} ${escapeHtml(p.name)}${seedTag} — ${escapeHtml(p.school)}
      <button type="button" id="btn-jump-bracket">Locate in Bracket</button>
    </p>
    <p><b>Rank:</b> ${escapeHtml(st.rank_en || '')}</p>
    <p><b>Round:</b> ${escapeHtml(st.round_en || '')} — ${escapeHtml(st.match_label || '')}${escapeHtml(byeNote)}</p>
    <p><b>Opponent:</b> ${escapeHtml(opp.label || 'None')}${oppBtnHtml}</p>
  `;

  highlightPlayerInBracket(p.player_id, false);

  const jumpBtn = document.getElementById('btn-jump-bracket');
  if (jumpBtn) {
    jumpBtn.addEventListener('click', () => {
      highlightPlayerInBracket(p.player_id, true);
    });
  }

  resultsEl.querySelectorAll('.opp-link-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const oppName = btn.getAttribute('data-opp-name') || '';
      document.getElementById('search-input').value = oppName;
      runBinarySearch(oppName);
    });
  });
}

async function runBinarySearch(query) {
  const trimmed = String(query || '').trim();
  const resultsEl = document.getElementById('search-results');
  if (!trimmed) {
    if (resultsEl) {
      resultsEl.hidden = false;
      resultsEl.innerHTML = '<p>Please enter a player name or #ID.</p>';
    }
    return;
  }

  activeSearchQuery = trimmed;
  try {
    const res = await fetch('./api.php?action=search&q=' + encodeURIComponent(trimmed));
    const data = await res.json();
    renderSearchResult(data);
  } catch (err) {
    if (resultsEl) {
      resultsEl.hidden = false;
      resultsEl.innerHTML = `<p><b>Search Error:</b> ${escapeHtml(err?.message || String(err))}</p>`;
    }
  }
}

async function callPython(url, body = null) {
  const infoEl = document.getElementById('info');

  if (window.location.protocol === 'file:') {
    infoEl.innerHTML = '<b>Please open this app via the web server URL instead of file://.</b>';
    return;
  }

  try {
    let fetchOptions = {};
    if (body) {
      fetchOptions = {
        method: 'POST',
        body: body,
      };
    }

    const res = await fetch(url, fetchOptions);
    const text = await res.text();

    let data;
    try {
      data = JSON.parse(text);
    } catch {
      infoEl.innerHTML =
        '<b>Backend returned non-JSON response:</b><br><small>' +
        text.slice(0, 200).replace(/</g, '&lt;') +
        '</small>';
      return;
    }

    infoEl.innerHTML = data.info_html;
    document.getElementById('bracket').innerHTML = data.bracket_html;

    if (Array.isArray(data.players)) {
      populatePlayerAutocomplete(data.players);
    }

    if (activeSearchQuery) {
      await runBinarySearch(activeSearchQuery);
    } else if (activeSearchedPlayerId !== null) {
      highlightPlayerInBracket(activeSearchedPlayerId, false);
    }
  } catch (err) {
    const errMsg = err && err.message ? err.message : String(err);
    infoEl.innerHTML = '<b>Connection failed:</b> ' + escapeHtml(errMsg);
  }
}

window.pickWinner = function (r, m, id) {
  callPython('./api.php?action=win&r=' + r + '&m=' + m + '&id=' + id);
};

document.getElementById('search-form').addEventListener('submit', (e) => {
  e.preventDefault();
  runBinarySearch(document.getElementById('search-input').value);
});

document.getElementById('btn-clear-search').addEventListener('click', () => {
  document.getElementById('search-input').value = '';
  activeSearchedPlayerId = null;
  activeSearchQuery = '';
  const resultsEl = document.getElementById('search-results');
  if (resultsEl) {
    resultsEl.hidden = true;
    resultsEl.innerHTML = '';
  }
  highlightPlayerInBracket(null);
});

document.getElementById('btn-import').onclick = () => {
  document.getElementById('file-input').click();
};

document.getElementById('file-input').onchange = (e) => {
  const file = e.target.files[0];
  if (!file) {
    return;
  }
  const reader = new FileReader();
  reader.onload = (ev) => {
    activeSearchedPlayerId = null;
    activeSearchQuery = '';
    const resultsEl = document.getElementById('search-results');
    if (resultsEl) {
      resultsEl.hidden = true;
      resultsEl.innerHTML = '';
    }
    callPython('./api.php?action=import', String(ev.target.result));
  };
  reader.readAsText(file, 'utf-8');
};

document.getElementById('btn-export').onclick = () => {
  window.location.href = './api.php?action=export';
};

document.getElementById('btn-next').onclick = () => {
  activeSearchedPlayerId = null;
  activeSearchQuery = '';
  const resultsEl = document.getElementById('search-results');
  if (resultsEl) {
    resultsEl.hidden = true;
    resultsEl.innerHTML = '';
  }
  callPython('./api.php?action=init');
};

callPython('./api.php?action=init');
