/*
 * BOM Studio 前端交互与 pywebview 桥接。
 * 主操作只有三个：选择/拖入文件、开始整理、导出 xlsx。
 */
(function () {
  'use strict';

  var state = { path: '', result: null };

  function $(id) { return document.getElementById(id); }

  function api() {
    return (window.pywebview && window.pywebview.api) || null;
  }

  /* 不同 pywebview 版本对方法名的暴露略有差异：snake_case 与 camelCase 都试。 */
  function call(name) {
    var bridge = api();
    if (!bridge) return Promise.reject(new Error('桥接尚未就绪'));
    var candidates = [name, toCamel(name)];
    for (var i = 0; i < candidates.length; i += 1) {
      if (typeof bridge[candidates[i]] === 'function') {
        return bridge[candidates[i]].apply(bridge, Array.prototype.slice.call(arguments, 1));
      }
    }
    return Promise.reject(new Error('接口不存在：' + name));
  }

  function toCamel(name) {
    return name.replace(/_([a-z])/g, function (_, letter) { return letter.toUpperCase(); });
  }

  function setStatus(text) {
    $('status').textContent = '状态：' + text;
  }

  function showError(message) {
    var box = $('errorBox');
    if (!message) {
      box.hidden = true;
      box.textContent = '';
      return;
    }
    box.hidden = false;
    box.textContent = message;
  }

  function escapeHtml(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function optionsFromForm() {
    var options = {};
    document.querySelectorAll('[data-option]').forEach(function (input) {
      options[input.getAttribute('data-option')] = input.checked;
    });
    return options;
  }

  function setFile(path) {
    state.path = path;
    state.result = null;
    $('fileInfo').textContent = path ? '已选择：' + path.split(/[\\/]/).pop() : '尚未选择文件';
    $('processBtn').disabled = !path;
    $('exportBtn').disabled = true;
    $('previewBody').innerHTML = '<tr><td colspan="9" class="empty">整理后在这里预览</td></tr>';
    $('previewCount').textContent = '0 行';
    $('warningInfo').textContent = '';
    showError('');
  }

  function renderPreview(rows) {
    var body = $('previewBody');
    if (!rows || !rows.length) {
      body.innerHTML = '<tr><td colspan="9" class="empty">没有可显示的数据行</td></tr>';
      $('previewCount').textContent = '0 行';
      return;
    }
    var html = '';
    rows.forEach(function (row) {
      var cls = row.row_type === 'ALT' ? ' class="alt"' : '';
      html += '<tr' + cls + '>' +
        '<td>' + escapeHtml(row.side) + '</td>' +
        '<td>' + escapeHtml(row.seq) + '</td>' +
        '<td>' + escapeHtml(row.refdes) + '</td>' +
        '<td>' + escapeHtml(row.code) + '</td>' +
        '<td>' + escapeHtml(row.qty) + '</td>' +
        '<td>' + escapeHtml(row.unit) + '</td>' +
        '<td>' + escapeHtml(row.name) + '</td>' +
        '<td>' + escapeHtml(row.spec) + '</td>' +
        '<td>' + escapeHtml(row.note) + '</td>' +
        '</tr>';
    });
    body.innerHTML = html;
    $('previewCount').textContent = rows.length + ' 行';
  }

  function handleResult(payload) {
    if (!payload || !payload.ok) {
      showError(payload && payload.message ? payload.message : '处理失败');
      setStatus('出错');
      return;
    }
    state.result = payload;
    showError('');
    renderPreview(payload.preview);
    var stats = payload.stats || {};
    var warnings = payload.warnings || [];
    $('warningInfo').textContent = warnings.length
      ? warnings.length + ' 条提示（W9001 用量已按位号数修正 / W9002 面别冲突等）'
      : '';
    setStatus('已读取 ' + (stats.total_rows || 0) + ' 行，主供 ' + (stats.main_rows || 0) +
      ' 条，替代 ' + (stats.alt_rows || 0) + ' 条');
    $('exportBtn').disabled = false;
  }

  function bindEvents() {
    $('pickFile').addEventListener('click', function () {
      call('pick_file').then(function (path) {
        if (path) setFile(path);
        else showError('未选择文件；也可把文件拖入下方 .bat 脚本完成整理');
      }).catch(function (error) { showError(error.message || String(error)); });
    });

    $('processBtn').addEventListener('click', function () {
      if (!state.path) return;
      setStatus('正在整理…');
      call('process', state.path, optionsFromForm()).then(handleResult)
        .catch(function (error) { showError(error.message || String(error)); });
    });

    $('exportBtn').addEventListener('click', function () {
      call('export', '').then(function (payload) {
        if (!payload || !payload.ok) {
          showError(payload && payload.message ? payload.message : '导出失败');
          return;
        }
        showError('');
        setStatus('已导出：' + payload.path);
      }).catch(function (error) { showError(error.message || String(error)); });
    });

    var zone = $('dropzone');
    zone.addEventListener('dragover', function (event) {
      event.preventDefault();
      zone.classList.add('dragging');
    });
    zone.addEventListener('dragleave', function () { zone.classList.remove('dragging'); });
    zone.addEventListener('drop', function (event) {
      event.preventDefault();
      zone.classList.remove('dragging');
      var file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      var path = file && (file.path || file.name);
      if (!path) {
        showError('浏览器未提供本地路径，请点击「选择文件」或使用「拖入整理.bat」');
        return;
      }
      call('handle_drop', path).then(function (payload) {
        if (payload && payload.ok) setFile(payload.path);
        else showError(payload && payload.message ? payload.message : '拖入失败');
      }).catch(function () {
        showError('拖拽桥接受限，请点击「选择文件」或使用「拖入整理.bat」');
      });
    });
  }

  function init() {
    bindEvents();
    call('version').then(function (text) {
      $('version').textContent = text || 'v1.0.0';
    }).catch(function () { /* 版本号显示失败不影响主流程 */ });
    setStatus('就绪');
  }

  if (window.pywebview) init();
  else window.addEventListener('pywebviewready', init);
}());
