/* BOM Studio v1.4.1 前端：拖入只记文件名并立即变绿，整理时后端定位原始路径。
 * 不再用 FileReader 读取内容，避免企业加密环境下读到密文导致“读取失败/弹选择框”。 */
(function () {
  'use strict';

  var state = {
    name: '',
    path: '',
    mtime: 0,
    result: null,
    outputPath: '',
    sourceWarning: ''
  };
  var heartbeatTimer = null;

  function $(id) { return document.getElementById(id); }

  function baseName(value) {
    var text = String(value || '');
    var parts = text.split(/[\\/]/);
    return parts[parts.length - 1] || text;
  }

  function call(name) {
    var args = Array.prototype.slice.call(arguments, 1);
    return fetch('/api/' + name, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args)
    }).then(function (resp) {
      if (!resp.ok) { throw new Error('服务返回 HTTP ' + resp.status); }
      return resp.json();
    }).then(function (payload) {
      if (payload && payload.ok === true &&
          Object.prototype.hasOwnProperty.call(payload, 'value') &&
          typeof payload.value === 'string') {
        return payload.value;
      }
      return payload;
    });
  }

  function setStatus(text) { $('status').textContent = '状态：' + text; }

  function showError(message) {
    var box = $('errorBox');
    if (!message) { box.hidden = true; box.textContent = ''; return; }
    box.hidden = false;
    box.textContent = message;
  }

  function escapeHtml(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* ---------- 主 BOM 文件：拖入即显示文件名并变绿 ---------- */
  function setMainFile(name, path, mtime) {
    state.name = name || '';
    state.path = path || '';
    state.mtime = Number(mtime || 0);
    state.sourceWarning = '';
    var info = $('fileInfo');
    if (state.name) {
      info.textContent = '已拖入：' + state.name;
      info.className = 'hint-green';
      info.title = state.path || state.name;
    } else {
      info.textContent = '拖入待整理的BOM进来';
      info.className = 'hint-blue';
      info.title = '';
    }
    $('processBtn').disabled = !state.name;
    $('exportBtn').disabled = true;
    $('previewBody').innerHTML = '<tr><td colspan="8" class="empty">整理后在这里预览</td></tr>';
    $('previewCount').textContent = '0 行';
    $('warningInfo').textContent = '';
    $('resultBox').hidden = true;
    $('resultSummary').innerHTML = '';
    $('outputPath').textContent = '';
    $('progressWrap').hidden = true;
    showError('');
  }

  /* ---------- 三个数据源：只显示文件名，绿色表示已载入 ---------- */
  function setSource(inputId, name, path, mtime) {
    var input = $(inputId);
    if (!input) { return; }
    var display = name ? baseName(name) : '';
    input.value = display;
    input.title = path || display;
    input.dataset.name = name || '';
    input.dataset.mtime = String(mtime || 0);
    if (path) { input.dataset.path = path; }
    else { delete input.dataset.path; }
    input.classList.toggle('input-loaded', !!display);
  }

  function resolveFile(name, mtime) {
    return call('resolve_file', name, Number(mtime || 0)).then(function (payload) {
      if (payload && payload.ok && payload.path) { return payload.path; }
      return '';
    }).catch(function () { return ''; });
  }

  /* ---------- 拖拽绑定 ---------- */
  function bindDrop(zone, label, onFile) {
    if (!zone) { return; }
    var depth = 0;
    zone.addEventListener('dragenter', function (event) {
      event.preventDefault();
      event.stopPropagation();
      depth += 1;
      zone.classList.add('drag-over');
    });
    zone.addEventListener('dragover', function (event) {
      event.preventDefault();
      event.stopPropagation();
      if (event.dataTransfer) { event.dataTransfer.dropEffect = 'copy'; }
      zone.classList.add('drag-over');
    });
    zone.addEventListener('dragleave', function (event) {
      event.preventDefault();
      event.stopPropagation();
      depth = Math.max(0, depth - 1);
      if (depth === 0) { zone.classList.remove('drag-over'); }
    });
    zone.addEventListener('drop', function (event) {
      event.preventDefault();
      event.stopPropagation();
      depth = 0;
      zone.classList.remove('drag-over');
      var files = event.dataTransfer && event.dataTransfer.files;
      var file = files && files[0];
      if (!file) { setStatus('未检测到文件，请从资源管理器直接拖入'); return; }
      onFile(file);
    });
  }

  function onMainFile(file) {
    var name = file.name || '';
    if (!name) { return; }
    /* 立即变绿并显示文件名，不读取内容、不弹窗 */
    setMainFile(name, '', file.lastModified || 0);
    setStatus('已拖入：' + name + '，正在定位文件位置…');
    resolveFile(name, file.lastModified).then(function (path) {
      if (!path) {
        setStatus('已拖入：' + name + '，整理时自动定位（找不到会请你选择一次）');
        return;
      }
      if (state.name !== name) { return; }
      state.path = path;
      state.mtime = file.lastModified || 0;
      $('fileInfo').title = path;
      setStatus('已拖入：' + name + '，位置已确认');
    });
  }

  function onSourceFile(inputId, label, file) {
    var name = file.name || '';
    if (!name) { return; }
    setSource(inputId, name, '', file.lastModified || 0);
    setStatus(label + '已拖入：' + name + '，正在定位文件位置…');
    resolveFile(name, file.lastModified).then(function (path) {
      var input = $(inputId);
      if (!input || input.dataset.name !== name) { return; }
      if (!path) {
        setStatus(label + '已拖入：' + name + '，整理时自动定位');
        return;
      }
      setSource(inputId, name, path, file.lastModified || 0);
      setStatus(label + '已拖入：' + name + '，位置已确认');
    });
  }

  /* ---------- 整理前解析路径 ---------- */
  function ensureMainPath() {
    if (state.path) { return Promise.resolve(state.path); }
    if (!state.name) { return Promise.resolve(''); }
    return resolveFile(state.name, state.mtime).then(function (path) {
      if (path) {
        state.path = path;
        $('fileInfo').title = path;
        setStatus('已定位：' + state.name);
        return path;
      }
      showError('没有自动找到「' + state.name + '」的位置，请在弹出窗口中选择该文件。');
      setStatus('请在弹出窗口中选择：' + state.name);
      return call('pick_file').then(function (picked) {
        if (!picked) {
          showError('未选择文件，窗口保持打开，可重新拖入或重试。');
          setStatus('未选择文件');
          return '';
        }
        setMainFile(baseName(picked), picked, 0);
        showError('');
        return picked;
      });
    });
  }

  function collectOptions() {
    var defs = [
      ['templatePath', 'template_path', '标准模板'],
      ['stockPath', 'stock_path', '现存量表'],
      ['catalogPath', 'catalog_path', '仓库材料表']
    ];
    var options = {};
    var missing = [];
    var chain = Promise.resolve();

    defs.forEach(function (def) {
      chain = chain.then(function () {
        var input = $(def[0]);
        if (!input) { return; }
        var path = input.dataset.path || '';
        if (path) { options[def[1]] = path; return; }
        var name = (input.dataset.name || input.value || '').trim();
        if (!name) { return; }
        return resolveFile(name, input.dataset.mtime).then(function (found) {
          if (found) {
            options[def[1]] = found;
            setSource(def[0], name, found, input.dataset.mtime);
          } else {
            missing.push(def[2] + '（' + name + '）');
          }
        });
      });
    });

    return chain.then(function () {
      return { options: options, missing: missing };
    });
  }

  /* ---------- 结果渲染 ---------- */
  function showProgress(text) {
    $('progressWrap').hidden = false;
    $('progressText').textContent = text || '正在整理，请稍候…';
    $('processBtn').disabled = true;
  }

  function hideProgress() {
    $('progressWrap').hidden = true;
    $('processBtn').disabled = !state.name;
  }

  function renderPreview(rows) {
    var body = $('previewBody');
    if (!rows || !rows.length) {
      body.innerHTML = '<tr><td colspan="8" class="empty">没有可显示的数据行</td></tr>';
      $('previewCount').textContent = '0 行';
      return;
    }
    var html = '';
    rows.forEach(function (row) {
      var qty = (row.qty === '' || row.qty === undefined || row.qty === null)
        ? '' : String(Math.round(Number(row.qty)));
      html += '<tr><td>' + escapeHtml(row.seq) + '</td><td>' + escapeHtml(row.refdes) +
        '</td><td>' + escapeHtml(row.code) + '</td><td>' + escapeHtml(qty) +
        '</td><td>' + escapeHtml(row.unit) + '</td><td>' + escapeHtml(row.name) +
        '</td><td>' + escapeHtml(row.spec) + '</td><td>' + escapeHtml(row.note) + '</td></tr>';
    });
    body.innerHTML = html;
    $('previewCount').textContent = rows.length + ' 行';
  }

  function showResult(stats, warnings, outputPath, message) {
    $('resultBox').hidden = false;
    var items = [
      ['主供行', stats.main_rows || 0], ['替代行', stats.alt_rows || 0],
      ['跳过签字', stats.skipped_signature || 0], ['A/B 分段', stats.segments || 0],
      ['数据行', stats.total_rows || 0]
    ];
    var html = '<div class="stat-grid">';
    items.forEach(function (item) {
      html += '<div class="stat-item"><span class="stat-num">' + escapeHtml(item[1]) +
        '</span><span class="stat-label">' + escapeHtml(item[0]) + '</span></div>';
    });
    html += '</div>';
    if (warnings && warnings.length) {
      html += '<div class="result-warn">提示 ' + warnings.length + ' 条</div>';
    }
    if (message) { html += '<div class="result-msg">' + escapeHtml(message) + '</div>'; }
    $('resultSummary').innerHTML = html;
    $('outputPath').textContent = outputPath || '（无）';
  }

  function handleResult(payload) {
    hideProgress();
    if (!payload || !payload.ok) {
      showError(payload && payload.message ? payload.message : '整理失败');
      setStatus('整理失败，窗口保持打开，可重试');
      return;
    }
    state.result = payload;
    state.outputPath = payload.output_path || '';
    showError(state.sourceWarning || '');
    renderPreview(payload.preview || []);
    showResult(payload.stats || {}, payload.warnings || [], state.outputPath, payload.message);
    $('warningInfo').textContent = (payload.warnings || []).length ?
      ((payload.warnings || []).length + ' 条提示') : '';
    $('exportBtn').disabled = !state.outputPath;
    setStatus('整理完成：主供 ' + ((payload.stats || {}).main_rows || 0) +
      ' 条，替代 ' + ((payload.stats || {}).alt_rows || 0) + ' 条');
  }

  /* ---------- 事件 ---------- */
  function bindEvents() {
    bindDrop($('dropzone'), 'BOM 文件', onMainFile);
    var labels = { templatePath: '标准模板', stockPath: '现存量表', catalogPath: '仓库材料表' };
    ['templatePath', 'stockPath', 'catalogPath'].forEach(function (id) {
      var input = $(id);
      var item = input && input.parentElement;
      if (!item) { return; }
      var label = labels[id] || '数据源';
      bindDrop(item, label, function (file) { onSourceFile(id, label, file); });
    });

    $('processBtn').addEventListener('click', function () {
      if (!state.name && !state.path) {
        showError('请先拖入待整理的 BOM 文件。');
        return;
      }
      showError('');
      showProgress('正在定位文件并整理…');
      setStatus('正在整理…');
      ensureMainPath().then(function (path) {
        if (!path) { hideProgress(); return null; }
        return collectOptions().then(function (result) {
          state.sourceWarning = result.missing.length
            ? ('提示：以下数据源未定位，本次使用内置数据：' + result.missing.join('、'))
            : '';
          return call('process', path, result.options);
        });
      }).then(function (payload) {
        if (payload === null) { return; }
        handleResult(payload);
      }).catch(function (error) {
        hideProgress();
        showError('整理请求失败：' + error.message);
        setStatus('整理失败，可重试');
      });
    });

    $('exportBtn').addEventListener('click', function () {
      call('open_output', state.outputPath).then(function (payload) {
        if (!payload || !payload.ok) {
          showError(payload && payload.message ? payload.message : '打开失败');
          return;
        }
        showError('');
        setStatus('已打开输出文件');
      }).catch(function (error) { showError('打开失败：' + error.message); });
    });

    /* 拖到页面空白处时不打开文件，避免浏览器跳走 */
    document.addEventListener('dragover', function (event) { event.preventDefault(); });
    document.addEventListener('drop', function (event) { event.preventDefault(); });
  }

  function startHeartbeat() {
    if (heartbeatTimer) { return; }
    heartbeatTimer = window.setInterval(function () {
      fetch('/api/ping', { cache: 'no-store' }).catch(function () {});
    }, 20000);
  }

  function init() {
    bindEvents();

    call('version').then(function (text) {
      if (text) { $('appTitle').textContent = text; }
    }).catch(function () {});

    call('builtin_sources').then(function (data) {
      if (!data || !data.ok) { return; }
      if (data.template) { setSource('templatePath', baseName(data.template), data.template, 0); }
      if (data.stock) { setSource('stockPath', baseName(data.stock), data.stock, 0); }
      if (data.catalog) { setSource('catalogPath', baseName(data.catalog), data.catalog, 0); }
    }).catch(function () {});

    fetch('/api/initial', { cache: 'no-store' })
      .then(function (resp) { return resp.json(); })
      .then(function (data) {
        if (data && data.path) {
          setMainFile(baseName(data.path), data.path, 0);
          setStatus('已载入拖入的文件，点击「开始整理」即可');
        } else {
          setStatus('就绪：拖入文件后点击「开始整理」');
        }
      })
      .catch(function () { setStatus('就绪'); });

    startHeartbeat();
    window.addEventListener('beforeunload', function () {
      if (navigator.sendBeacon) { navigator.sendBeacon('/api/close', ''); }
      else { fetch('/api/close', { method: 'POST', body: '[]', keepalive: true }); }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
}());
