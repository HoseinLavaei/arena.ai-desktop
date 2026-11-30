  /* ---------------------------------------------------------------------- */
  /* Pages: Settings and Connectors open in the main area, not as dialogs   */
  /* (the approved design). The sidebar stays; any chat or New chat closes  */
  /* the page.                                                              */
  /* ---------------------------------------------------------------------- */
  let _pageClose = null;
  function showPage(id, title, node, onClose = null) {
    const host = els.pageHost || (els.pageHost = document.getElementById('pageHost'));
    if (!host) return;
    if (_pageClose) { const prev = _pageClose; _pageClose = null; prev(); }
    host.replaceChildren(node);
    host.hidden = false;
    els.app?.setAttribute('data-page', id);
    _pageClose = onClose;
    if (els.topbarTitle) els.topbarTitle.textContent = title;
    document.querySelectorAll('.sidebar-nav [data-action]').forEach((n) => {
      const on = (id === 'settings' && n.dataset.action === 'settings') || (id === 'connectors' && n.dataset.action === 'connectors-page');
      if (on) n.setAttribute('aria-current', 'page'); else n.removeAttribute('aria-current');
    });
    hydrateIcons(host);
  }

  function closePage() {
    const host = els.pageHost || document.getElementById('pageHost');
    if (!host || host.hidden) return;
    host.hidden = true;
    host.replaceChildren();
    els.app?.removeAttribute('data-page');
    document.querySelectorAll('.sidebar-nav [aria-current]').forEach((n) => n.removeAttribute('aria-current'));
    if (_pageClose) { const fn = _pageClose; _pageClose = null; fn(); }
    updateTopbarTitle();
  }

  /* Connectors page: the approved Connectors screen. Arena connectors (run by
     arena.ai for the Arena Agent) and MCP servers (run on this PC for the
     Local Agent and your own keys) stay in separate sections. */
  const _connPage = { query: '', category: 'All', kind: 'all' };
  function connCard(logo, name, control, desc, { onOpen = null, title = '' } = {}) {
    const card = el('div', { class: 'a-conn', title },
      el('span', { class: 'a-conn__icon' }, logo),
      el('span', { class: 'a-conn__name', text: name }),
      control || el('span'),
      el('span', { class: 'a-conn__desc', text: desc }));
    if (onOpen) {
      card.classList.add('is-clickable');
      card.addEventListener('click', (event) => { if (!event.target.closest('button, input, label')) onOpen(); });
    }
    return card;
  }
  function connSwitch(label, checked, onChange, disabled = false) {
    const input = el('input', { class: 'a-switch', type: 'checkbox', role: 'switch', 'aria-label': label, checked, disabled });
    input.addEventListener('change', () => onChange(input.checked));
    return input;
  }
  function connButton(text, onClick, primary = false) {
    return el('button', { class: `a-btn a-btn--sm${primary ? ' a-btn--primary' : ''}`, type: 'button', onclick: onClick }, el('span', { text }));
  }
  function dsSeg(label, options, value, onPick) {
    return el('div', { class: 'a-seg', role: 'radiogroup', 'aria-label': label },
      ...options.map(([id, text]) => el('button', {
        class: 'a-seg__item', type: 'button', role: 'radio', 'aria-checked': String(id === value), text,
        onclick: () => onPick(id)
      })));
  }

  function renderConnectorsPage() {
    const page = el('div', { class: 'a-settings__page conn-page' });
    page.appendChild(el('div', { class: 'page-head' },
      el('div', {},
        el('h1', { class: 'a-settings__title', text: 'Connectors' }),
        el('p', { class: 'a-settings__lede', text: ownMode()
          ? 'MCP servers give your own-key models tools. They run on this computer.'
          : 'Arena connectors run on arena.ai for the Arena Agent. MCP servers run on this computer for the Local Agent and your own keys.' })),
      el('div', { class: 'a-row' },
        el('button', { class: 'a-btn a-btn--sm', type: 'button', 'data-tip': 'Open mcp.json in your editor', onclick: () => void openConnectorConfig() },
          iconEl('file-text'), el('span', { text: 'Edit mcp.json' })),
        el('button', { class: 'a-btn a-btn--sm a-btn--primary', type: 'button', 'data-tip': 'Add a server by command, URL or JSON', onclick: () => openCliConnectorModal() },
          iconEl('plus'), el('span', { text: 'Add server' })))));

    if (!ownMode()) {
      const arena = arenaConnectorsList();
      page.appendChild(el('p', { class: 'a-group__label', text: `Arena connectors · ${arena.length}` }));
      const grid = el('div', { class: 'a-conns conn-section' });
      if (!state.authenticated) grid.appendChild(el('p', { class: 'conn-note', text: 'Sign in to arena.ai to use Gmail, Drive, GitHub and the other Arena connectors.' }));
      arena.forEach((item) => {
        const connected = Boolean(item.connected || item.auth_status === 'connected');
        const control = state.arenaConnectorBusy.has(item.slug) ? el('span', { class: 'mini-spinner' })
          : connected ? connSwitch(`Use ${item.name} in Agent Mode`, !state.arenaConnectorsOff.has(item.slug), (on) => setArenaConnectorEnabled(item, on))
            : connButton('Connect', () => void connectArenaConnectorFlow(item));
        grid.appendChild(connCard(connectorLogoNode(item), item.name, control,
          item.description || (connected ? 'Connected to your arena.ai account' : 'Not connected')));
      });
      page.appendChild(grid);
    }

    const servers = connectorServersList();
    page.appendChild(el('p', { class: 'a-group__label', text: 'On this computer' }));
    const mine = el('div', { class: 'a-conns conn-section' });
    if (!servers.length) mine.appendChild(el('p', { class: 'conn-note', text: 'No MCP servers yet. Add one from the catalogue below.' }));
    servers.forEach((server) => {
      const name = String(server.name || server.id || '');
      const tools = Array.isArray(server.tools) ? server.tools.length : 0;
      const connected = Boolean(server.running || server.status === 'connected');
      const failed = server.status === 'error' || Boolean(server.error);
      const desc = !server.enabled ? 'Off' : failed ? `Failed: ${String(server.error || 'could not start').slice(0, 90)}`
        : connected ? `Connected · ${tools} tool${tools === 1 ? '' : 's'}` : 'Starts when a chat needs it';
      const control = state.connectorBusy.has(name) ? el('span', { class: 'mini-spinner' })
        : connSwitch(`Turn ${name} ${server.enabled ? 'off' : 'on'}`, Boolean(server.enabled),
          (on) => void runConnectorAction(name, () => API.setConnectorEnabled(name, on)));
      const card = connCard(connectorLogoNode(server), server.title || name, control, desc, { onOpen: () => openConnectorDetails(server), title: `Open ${name}` });
      if (failed) card.classList.add('is-error');
      mine.appendChild(card);
    });
    page.appendChild(mine);

    const all = connectorPresetsList();
    const cats = ['All', ...new Set(all.map((p) => p.category || 'Developer'))];
    const q = _connPage.query.trim().toLowerCase();
    const shown = all
      .filter((p) => (_connPage.category === 'All' || (p.category || 'Developer') === _connPage.category)
        && (_connPage.kind === 'all' || (_connPage.kind === 'remote' ? p.kind === 'remote' : p.kind !== 'remote'))
        && (!q || `${p.name} ${p.vendor} ${p.description} ${p.category}`.toLowerCase().includes(q)))
      .sort((a, b) => Number(Boolean(a.installed)) - Number(Boolean(b.installed))
        || Number(Boolean(b.found)) - Number(Boolean(a.found)) || presetMissing(a).length - presetMissing(b).length);
    const search = el('input', { class: 'a-input', type: 'search', placeholder: 'Search servers', 'aria-label': 'Search servers', value: _connPage.query });
    search.addEventListener('input', () => {
      _connPage.query = search.value;
      renderConnectorsPage();
      const again = document.querySelector('.conn-page .a-input-icon input');
      again?.focus();
      again?.setSelectionRange(search.value.length, search.value.length);
    });
    page.appendChild(el('div', { class: 'conn-catalogue-head' },
      el('p', { class: 'a-group__label' }, el('span', { text: 'Catalogue ' }), el('span', { class: 'conn-count', text: `· ${all.length}` })),
      el('div', { class: 'a-row conn-filters' },
        el('div', { class: 'a-input-icon' }, iconEl('search'), search),
        dsSeg('Where it runs', [['all', 'All'], ['local', 'On this PC'], ['remote', 'Hosted']], _connPage.kind, (id) => { _connPage.kind = id; renderConnectorsPage(); }))));
    page.appendChild(el('div', { class: 'conn-cats' },
      dsSeg('Category', cats.map((c) => [c, c]), _connPage.category, (id) => { _connPage.category = id; renderConnectorsPage(); })));
    const catalogue = el('div', { class: 'a-conns' });
    if (!all.length) catalogue.appendChild(el('p', { class: 'conn-note', text: state.connectorsLoading ? 'Loading the catalogue…' : (state.connectorsError || 'The catalogue did not load.') }));
    shown.forEach((preset) => {
      const missing = presetMissing(preset);
      const control = preset.installed ? el('span', { class: 'conn-added', text: 'Added' }) : connButton('Add', () => openPresetConnectorModal(preset));
      const where = preset.kind === 'remote' ? 'Hosted · sign in' : preset.found ? 'Found on this PC'
        : missing.length ? `Needs ${missing.map((k) => connectorRuntimes()[k]?.label || k).join(', ')}` : '';
      const card = connCard(connectorLogoNode(preset), preset.name, control, preset.description || '', { title: preset.vendor || '' });
      if (where) card.appendChild(el('span', { class: `conn-tag${preset.found ? ' is-found' : missing.length && preset.kind !== 'remote' ? ' is-warn' : ''}`, text: where }));
      catalogue.appendChild(card);
    });
    page.appendChild(catalogue);
    const host = els.pageHost || document.getElementById('pageHost');
    if (els.app?.dataset.page === 'connectors' && host) { host.replaceChildren(page); hydrateIcons(host); }
    return page;
  }

  function openConnectorsPage() {
    showPage('connectors', 'Connectors', renderConnectorsPage());
    try { void loadConnectors({ silent: true }); } catch { /* shown on the page */ }
    if (!ownMode() && state.authenticated) { try { void loadArenaConnectors({ silent: true }); } catch { /* shown on the page */ } }
  }
