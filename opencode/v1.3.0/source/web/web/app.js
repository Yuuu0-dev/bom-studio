/* BOM Studio v1.4.0 前端：极简面板，只保留拖拽入口与两个动作按钮。 */
(function () {
  'use strict';

  var state = { path: '', result: null, outputPath: '' };
  var heartbeatTimer = null;

  function $(id) { return document.getElementById(id); }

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

  function readFileAsBase64(file) {
    return new Promise(function (resolve, reject) {
      if (typeof FileReader === 'undefined') {
        reject(new Error('当前浏览器不支持本地文件读取'));
        return;
      }
      var reader = new FileReader();
      reader.onload = function (event) {
        var bytes = new Uint8Array(event.target.result || new ArrayBuffer(0));
        var chunk = 0x8000, parts = [];
        for (var i = 0; i < bytes.length; i += chunk) {
          parts.push(String.fromCharCode.apply(null, bytes.subarray(i, i + chunk)));
        }
        try { resolve(btoa(parts.join(''))); }
        catch (error) { reject(new Error('文件数据编码失败：' + error.message)); }
      };
      reader.onerror = function () { reject(new Error('读取文件失败')); };
      reader.readAsArrayBuffer(file);
    });
  }

  function uploadFile(file, label) {
    var name = file.name || 'upload.bin';
    setStatus('正在读取' + label + '：' + name);
    return readFileAsBase64(file).then(function (data) {
      return call('upload', name, data);
    });
  }

  function fallbackPicker(message) {
    showError(message);
    setStatus('浏览器无法读取文件内容，已打开原生选择窗口…');
    return call('pick_file').then(function (path) {
      if (!path) { setStatus('未选择文件，窗口保持打开'); return ''; }
      showError('');
      return path;
    }).catch(function (error) {
      showError('打开选择窗口失败：' + error.message);
      return '';
    });
  }

  function setFile(path) {
    state.path = path || '';
    state.result = null;
    state.outputPath = '';
    var info = $('fileInfo');
    if (path) {
      info.textContent = '已读取：' + path.split(/[\\/]/).pop();
      info.className = 'hint-green';
    } else {
      info.textContent = '拖入待整理的BOM进来';
      info.className = 'hint-blue';
    }
    $('processBtn').disabled = !path;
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

  function setSource(inputId, path) {
    var input = $(inputId);
    if (!input || !path) { return; }
    input.value = path;
    input.classList.add('input-loaded');
  }

  function optionsFromForm() {
    var options = {};
    var template = ($('templatePath').value || '').trim();
    var stock = ($('stockPath').value || '').trim();
    var catalog = ($('catalogPath').value || '').trim();
    if (template) { options.template_path = template; }
    if (stock) { options.stock_path = stock; }
    if (catalog) { options.catalog_path = catalog; }
    return options;
  }

  function showProgress(text) {
    $('progressWrap').hidden = false;
    $('progressText').textContent = text || '正在整理，请稍候…';
    $('processBtn').disabled = true;
  }

  function hideProgress() {
    $('progressWrap').hidden = true;
    $('processBtn').disabled = !state.path;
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
    showError('');
    renderPreview(payload.preview || []);
    showResult(payload.stats || {}, payload.warnings || [], state.outputPath, payload.message);
    $('warningInfo').textContent = (payload.warnings || []).length ?
      ((payload.warnings || []).length + ' 条提示') : '';
    $('exportBtn').disabled = !state.outputPath;
    setStatus('整理完成：主供 ' + ((payload.stats || {}).main_rows || 0) +
      ' 条，替代 ' + ((payload.stats || {}).alt_rows || 0) + ' 条');
  }

  function bindDrop(inputId, label, isMain) {
    var input = $(inputId);
    var zone = isMain ? $('dropzone') : input;
    if (!zone) { return; }
    zone.addEventListener('dragover', function (event) {
      event.preventDefault();
      zone.classList.add('dragging');
    });
    zone.addEventListener('dragleave', function () { zone.classList.remove('dragging'); });
    zone.addEventListener('drop', function (event) {
      event.preventDefault();
      zone.classList.remove('dragging');
      var file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      if (!file) { setStatus('未检测到拖入的文件'); return; }
      uploadFile(file, label).then(function (payload) {
        if (!payload || !payload.ok) {
          return fallbackPicker(label + '导入失败：' + ((payload && payload.message) || '未知错误'));
        }
        var kind = payload.format;
        if (kind !== 'xls' && kind !== 'xlsx' && kind !== 'html_xls') {
          return fallbackPicker(label + '内容浏览器无法识别（可能被企业加密保护），已打开原生选择窗口，请重新选择同一文件。');
        }
        if (isMain) { setFile(payload.path); }
        else { setSource(inputId, payload.path); }
        setStatus(label + '已读取：' + payload.name);
        showError('');
        return '';
      }).then(function (path) {
        if (!path) { return; }
        if (isMain) { setFile(path); }
        else { setSource(inputId, path); }
      }).catch(function (error) {
        showError(label + '失败：' + error.message);
      });
    });
  }

  function bindEvents() {
    bindDrop(null, ' BOM 文件', true);
    bindDrop('templatePath', '标准模板', false);
    bindDrop('stockPath', '现存量表', false);
    bindDrop('catalogPath', '仓库材料表', false);

    $('processBtn').addEventListener('click', function () {
      if (!state.path) {
        showError('请先拖入待整理的 BOM 文件。');
        return;
      }
      showError('');
      showProgress('正在整理：' + state.path.split(/[\\/]/).pop());
      setStatus('正在整理…');
      call('process', state.path, optionsFromForm()).then(handleResult)
        .catch(function (error) {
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
      $('appTitle').textContent = text || 'BOM Studio';
    }).catch(function () {});

    call('builtin_sources').then(function (data) {
      if (!data || !data.ok) { return; }
      if (data.template) { setSource('templatePath', data.template); }
      if (data.stock) { setSource('stockPath', data.stock); }
      if (data.catalog) { setSource('catalogPath', data.catalog); }
    }).catch(function () {});

    fetch('/api/initial', { cache: 'no-store' })
      .then(function (resp) { return resp.json(); })
      .then(function (data) {
        if (data && data.path) {
          setFile(data.path);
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
