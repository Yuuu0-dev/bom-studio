/*
 * BOM Studio 面板前端（方案 A：本地 HTTP + 系统浏览器 --app 窗口）。
 *
 * 与源码 app/ui/web/app.js 的关系：HTML 结构、状态机、预览渲染全部保持一致，
 * 只把 pywebview 的 js_api 桥换成 fetch('/api/<name>')。后端把字符串返回值
 * 包成 {ok:true,value:...}，这里解包，因而 version / pick_file 的调用约定不变。
 *
 * 三个主操作：选择/拖入文件、开始整理、打开输出文件。
 * 任何失败都只更新错误框与状态栏，窗口与服务保持打开，可直接重试。
 */
(function () {
  'use strict';

  var state = { path: '', result: null, outputPath: '', aux: null };
  var heartbeatTimer = null;

  function $(id) { return document.getElementById(id); }

  /* 统一 API 调用：body 是位置参数数组。 */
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
    // v1.1：物料匹配数据源路径。
    var stock = $('stockPath') ? $('stockPath').value.trim() : '';
    var catalog = $('catalogPath') ? $('catalogPath').value.trim() : '';
    if (stock) { options.stock_path = stock; }
    if (catalog) { options.catalog_path = catalog; }
    return options;
  }

  function setFile(path) {
    state.path = path || '';
    state.result = null;
    state.outputPath = '';
    $('fileInfo').textContent = path ? '已选择：' + path.split(/[\\/]/).pop() : '尚未选择文件';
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

  function showProgress(text) {
    $('progressWrap').hidden = false;
    $('progressText').textContent = text || '正在整理，请稍候…';
    $('processBtn').disabled = true;
  }

  function hideProgress() {
    $('progressWrap').hidden = true;
    $('processBtn').disabled = !state.path;
  }

  /* ---- 辅助设计文件：网表 / 丝印 CSV 的位号与 B 面解析（v1.1 第 3 条） ---- */

  /* 从一段文本里抓位号：C33 / R12 / U5 / D3 / J1，兼容逗号、空格、Tab、换行分隔。 */
  function extractRefdes(text) {
    var found = {};
    var re = /\b([A-Za-z]{1,3}\d{1,5}[A-Za-z]?)\b/g;
    var m;
    while ((m = re.exec(text)) !== null) { found[m[1].toUpperCase()] = true; }
    return Object.keys(found);
  }

  /* B 面判定：整行含 B面/B 面/BOTTOM/BACK/背面/B_Silk/B.Cu 等标记。 */
  function isBackSideLine(line) {
    return /(^|[^A-Za-z])(B\s*面|B面|BOTTOM|BACK|背面|B[_. -]?SILK|B[_. -]?CU)([^A-Za-z]|$)/i.test(line);
  }

  function parseAuxText(text) {
    var lines = String(text || '').split(/\r?\n/);
    var back = {};
    var front = {};
    var backLines = 0;
    lines.forEach(function (line) {
      if (!line.trim()) { return; }
      var refs = extractRefdes(line);
      if (!refs.length) { return; }
      if (isBackSideLine(line)) {
        backLines += 1;
        refs.forEach(function (r) { back[r] = true; });
      } else {
        refs.forEach(function (r) { front[r] = true; });
      }
    });
    return {
      back: Object.keys(back),
      front: Object.keys(front),
      backLines: backLines,
      fileName: ''
    };
  }

  function renderAuxResult() {
    var box = $('auxResult');
    if (!box) { return; }
    var aux = state.aux;
    if (!aux) { box.hidden = true; box.innerHTML = ''; return; }
    box.hidden = false;
    var html = '<div class="aux-summary">识别位号 <b>' + (aux.back.length + aux.front.length) +
      '</b> 个，其中 <b class="back-count">B 面 ' + aux.back.length + '</b> 个</div>';
    if (aux.back.length) {
      html += '<div class="aux-refs"><span>B 面：</span>' + escapeHtml(aux.back.join('、')) + '</div>';
    }
    if (aux.note) {
      html += '<div class="aux-note">' + escapeHtml(aux.note) + '</div>';
    }
    box.innerHTML = html;
  }

  function clearAux() {
    state.aux = null;
    if ($('auxInfo')) { $('auxInfo').textContent = '尚未载入辅助文件'; }
    renderAuxResult();
  }

  function loadAuxFile(file) {
    if (!file) { return; }
    var name = file.name || '';
    var ext = (name.split('.').pop() || '').toLowerCase();
    var info = $('auxInfo');
    if (ext === 'pdf' || ext === 'pcb' || ext === 'pcbdoc' || ext === 'kicad_pcb') {
      info.textContent = '已选择：' + name;
      state.aux = {
        back: [], front: [], backLines: 0, fileName: name,
        note: '暂不支持直接解析 ' + ext.toUpperCase() +
          ' 二进制文件；请在 AD / KiCad 中另存为 CSV 或网表文本后重新拖入。'
      };
      renderAuxResult();
      return;
    }
    if (typeof FileReader === 'undefined') {
      info.textContent = '当前浏览器不支持本地文件读取';
      return;
    }
    var reader = new FileReader();
    reader.onload = function (event) {
      var aux = parseAuxText(event.target.result || '');
      aux.fileName = name;
      state.aux = aux;
      info.textContent = '已载入：' + name;
      renderAuxResult();
      setStatus('辅助文件已解析：B 面 ' + aux.back.length + ' 个位号');
    };
    reader.onerror = function () {
      info.textContent = '读取失败：' + name;
    };
    reader.readAsText(file, 'UTF-8');
    info.textContent = '正在读取：' + name;
  }

  function markBackSideRows(rows) {
    if (!state.aux || !state.aux.back.length || !rows) { return; }
    var back = {};
    state.aux.back.forEach(function (r) { back[r] = true; });
    rows.forEach(function (row) {
      var refs = extractRefdes(String(row.refdes || ''));
      row._back = refs.some(function (r) { return back[r]; });
    });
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
      var cls = row._back ? ' class="back-side"' : (row.row_type === 'ALT' ? ' class="alt"' : '');
      // v1.1：8 列，无面别；基本用量排第 4 且去小数点。
      var qty = (row.qty === '' || row.qty === undefined || row.qty === null)
        ? '' : String(Math.round(Number(row.qty)));
      html += '<tr' + cls + '>' +
        '<td>' + escapeHtml(row.seq) + '</td>' +
        '<td>' + escapeHtml(row.refdes) + '</td>' +
        '<td>' + escapeHtml(row.code) + '</td>' +
        '<td>' + escapeHtml(qty) + '</td>' +
        '<td>' + escapeHtml(row.unit) + '</td>' +
        '<td>' + escapeHtml(row.name) + '</td>' +
        '<td>' + escapeHtml(row.spec) + '</td>' +
        '<td>' + escapeHtml(row.note) + '</td>' +
        '</tr>';
    });
    body.innerHTML = html;
    $('previewCount').textContent = rows.length + ' 行';
  }

  function showResult(stats, warnings, outputPath, message) {
    var box = $('resultBox');
    box.hidden = false;
    var items = [
      ['主供行', stats.main_rows || 0],
      ['替代行', stats.alt_rows || 0],
      ['跳过签字', stats.skipped_signature || 0],
      ['A/B 分段', stats.segments || 0],
      ['数据行', stats.total_rows || 0]
    ];
    var html = '<div class="stat-grid">';
    items.forEach(function (item) {
      html += '<div class="stat-item"><span class="stat-num">' + escapeHtml(item[1]) +
              '</span><span class="stat-label">' + escapeHtml(item[0]) + '</span></div>';
    });
    html += '</div>';
    if (warnings && warnings.length) {
      html += '<div class="result-warn">提示 ' + warnings.length +
              ' 条（如 W9001 用量已按位号数修正 / W9002 面别冲突）</div>';
    }
    if (state.aux && state.aux.back.length) {
      var marked = (state.result && state.result.preview || []).filter(function (r) { return r._back; }).length;
      html += '<div class="result-bside">B 面标记：辅助文件识别 ' + state.aux.back.length +
        ' 个位号，本清单命中 <b>' + marked + '</b> 行（仅界面标记，不写入输出文件）</div>';
    }
    if (message) {
      html += '<div class="result-msg">' + escapeHtml(message) + '</div>';
    }
    $('resultSummary').innerHTML = html;
    $('outputPath').textContent = outputPath || '（无）';
  }

  function handleResult(payload) {
    hideProgress();
    if (!payload || !payload.ok) {
      showError(payload && payload.message ? payload.message : '处理失败');
      setStatus('整理失败，窗口保持打开，可修改文件后直接重试');
      return;
    }
    state.result = payload;
    state.outputPath = payload.output_path || '';
    showError('');
    markBackSideRows(payload.preview);
    renderPreview(payload.preview);
    var stats = payload.stats || {};
    var warnings = payload.warnings || [];
    showResult(stats, warnings, state.outputPath, payload.message);
    $('warningInfo').textContent = warnings.length ? (warnings.length + ' 条提示') : '';
    $('exportBtn').disabled = !state.outputPath;
    setStatus('整理完成：主供 ' + (stats.main_rows || 0) + ' 条，替代 ' +
      (stats.alt_rows || 0) + ' 条，跳过签字 ' + (stats.skipped_signature || 0) + ' 行');
  }

  function useTypedPath() {
    var value = ($('pathInput').value || '').trim();
    if (!value) {
      showError('请先粘贴 .xls / .xlsx 文件的完整路径，或点击「选择文件」。');
      return;
    }
    showError('');
    call('handle_drop', value).then(function (payload) {
      if (payload && payload.ok) {
        setFile(payload.path);
        setStatus(payload.message || '已载入文件，点击「开始整理」');
      } else {
        showError(payload && payload.message ? payload.message : '路径无效');
      }
    }).catch(function (error) {
      showError('路径校验失败：' + (error.message || String(error)));
    });
  }

  function bindEvents() {
    $('pickFile').addEventListener('click', function () {
      showError('');
      call('pick_file').then(function (path) {
        if (path) {
          setFile(path);
          $('pathInput').value = path;
          setStatus('已选择文件，点击「开始整理」');
        } else {
          setStatus('未选择文件，窗口保持打开，可重新选择');
        }
      }).catch(function (error) {
        showError('选择文件失败：' + (error.message || String(error)));
      });
    });

    // v1.2：三个数据源入口——选择按钮 + 拖拽（问题1：所有文件入口都能拖）。
    function bindDataSource(buttonId, inputId, label) {
      var btn = $(buttonId);
      var input = $(inputId);
      if (!btn || !input) { return; }
      btn.addEventListener('click', function () {
        showError('');
        call('pick_file').then(function (path) {
          if (path) {
            input.value = path;
            setStatus(label + '已设置：' + path.split(/[\\/]/).pop());
          } else {
            setStatus('未选择' + label + '，窗口保持打开');
          }
        }).catch(function (error) {
          showError('选择' + label + '失败：' + (error.message || String(error)));
        });
      });
      // 拖拽区：整个 datasource-item 容器 + 输入框本身都接受拖放。
      var zone = input.closest ? input.closest('.datasource-item') : input.parentNode;
      if (!zone) { zone = input; }
      zone.classList.add('ds-dropzone');
      zone.addEventListener('dragover', function (event) {
        event.preventDefault();
        if (event.dataTransfer) { event.dataTransfer.dropEffect = 'copy'; }
        zone.classList.add('dragging');
      });
      zone.addEventListener('dragleave', function (event) {
        // 只在真正离开容器时清除高亮，避免子元素间移动闪烁。
        if (!zone.contains(event.relatedTarget)) { zone.classList.remove('dragging'); }
      });
      zone.addEventListener('drop', function (event) {
        event.preventDefault();
        zone.classList.remove('dragging');
        var file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
        var path = file && (file.path || '');
        if (!path) {
          // 浏览器 app 窗口出于安全不暴露 file.path；自动弹出原生选文件框，
          // 让"拖一下"就能接着选到真实文件，避免用户以为拖拽没实现。
          setStatus('浏览器不提供完整路径，已为你打开「' + label + '」选择框…');
          call('pick_file').then(function (picked) {
            if (picked) {
              input.value = picked;
              setStatus(label + '已设置：' + picked.split(/[\\/]/).pop());
            } else {
              setStatus('未选择' + label + '，窗口保持打开');
            }
          }).catch(function (error) {
            showError('打开选择框失败：' + (error.message || String(error)));
          });
          return;
        }
        showError('');
        // 复用后端 handle_drop 做存在性/格式校验，但只填入本输入框，不改主 BOM 文件。
        call('handle_drop', path).then(function (payload) {
          if (payload && payload.ok) {
            input.value = payload.path || path;
            setStatus(label + '已拖入：' + path.split(/[\\/]/).pop());
          } else {
            showError(label + '拖入失败：' +
              ((payload && payload.message) || '文件不可读'));
          }
        }).catch(function (error) {
          showError(label + '拖入校验失败：' + (error.message || String(error)));
        });
      });
    }
    bindDataSource('pickTemplate', 'templatePath', '标准模板');
    bindDataSource('pickStock', 'stockPath', '现存量表');
    bindDataSource('pickCatalog', 'catalogPath', '仓库材料表');

    $('usePath').addEventListener('click', useTypedPath);
    $('pathInput').addEventListener('keydown', function (event) {
      if (event.key === 'Enter') { useTypedPath(); }
    });

    $('processBtn').addEventListener('click', function () {
      if (!state.path) {
        showError('请先选择或拖入 .xls / .xlsx 文件。');
        return;
      }
      showError('');
      showProgress('正在整理：' + state.path.split(/[\\/]/).pop() +
        '（由白名单 runtime\\python.exe 读取文件）…');
      setStatus('正在整理…');
      call('process', state.path, optionsFromForm()).then(handleResult)
        .catch(function (error) {
          hideProgress();
          showError('整理请求失败：' + (error.message || String(error)));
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
      }).catch(function (error) {
        showError('打开失败：' + (error.message || String(error)));
      });
    });

    /* 辅助设计文件：选择按钮 + 专属拖拽区。 */
    var pickAux = $('pickAux');
    var auxZone = $('auxDropzone');
    var auxInput = document.createElement('input');
    auxInput.type = 'file';
    auxInput.multiple = false;
    auxInput.accept = '.csv,.txt,.net,.pdf,.pcb,.pcbdoc,.kicad_pcb';
    auxInput.style.display = 'none';
    document.body.appendChild(auxInput);
    auxInput.addEventListener('change', function () {
      if (auxInput.files && auxInput.files[0]) { loadAuxFile(auxInput.files[0]); }
      auxInput.value = '';
    });
    if (pickAux) {
      pickAux.addEventListener('click', function () { auxInput.click(); });
    }
    if (auxZone) {
      auxZone.addEventListener('dragover', function (event) {
        event.preventDefault();
        auxZone.classList.add('dragging');
      });
      auxZone.addEventListener('dragleave', function () { auxZone.classList.remove('dragging'); });
      auxZone.addEventListener('drop', function (event) {
        event.preventDefault();
        auxZone.classList.remove('dragging');
        var file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
        loadAuxFile(file);
      });
    }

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
      var path = file && (file.path || '');
      if (!path) {
        // 浏览器 app 窗口不暴露 file.path：自动打开原生选文件框完成导入。
        setStatus('浏览器不提供完整路径，已为你打开文件选择框…');
        call('pick_file').then(function (picked) {
          if (picked) {
            setFile(picked);
            $('pathInput').value = picked;
            setStatus('已选择：' + picked.split(/[\\/]/).pop() + '，点击「开始整理」');
          } else {
            setStatus('未选择文件，窗口保持打开，可重试');
          }
        }).catch(function (error) {
          showError('打开文件选择框失败：' + (error.message || String(error)));
        });
        return;
      }
      showError('');
      call('handle_drop', path).then(function (payload) {
        if (payload && payload.ok) {
          setFile(payload.path);
          $('pathInput').value = payload.path;
          setStatus(payload.message || '已载入文件，点击「开始整理」');
        } else {
          showError(payload && payload.message ? payload.message : '拖入失败');
        }
      }).catch(function (error) {
        showError('拖入校验失败：' + (error.message || String(error)));
      });
    });
  }

  function startHeartbeat() {
    if (heartbeatTimer) { return; }
    /* 浏览器 app 窗口关闭后不再有心跳，服务空闲超时自动退出，不留僵尸进程。 */
    heartbeatTimer = window.setInterval(function () {
      fetch('/api/ping', { cache: 'no-store' }).catch(function () {});
    }, 20000);
  }

  function init() {
    bindEvents();
    call('version').then(function (text) {
      $('version').textContent = text || 'v1.0.1';
    }).catch(function () { /* 版本号显示失败不影响主流程 */ });

    /* 拖文件到 exe 图标启动时，后端把路径放进 /api/initial，这里自动填入。 */
    fetch('/api/initial', { cache: 'no-store' })
      .then(function (resp) { return resp.json(); })
      .then(function (data) {
        if (data && data.options && typeof data.options.formula_enhanced === 'boolean') {
          var input = document.querySelector('[data-option="formula_enhanced"]');
          if (input) { input.checked = data.options.formula_enhanced; }
        }
        if (data && data.path) {
          setFile(data.path);
          $('pathInput').value = data.path;
          setStatus('已载入拖入的文件，点击「开始整理」即可');
        } else {
          setStatus('就绪：选择或拖入文件后点击「开始整理」');
        }
      })
      .catch(function () { setStatus('就绪'); });

    startHeartbeat();
    window.addEventListener('beforeunload', function () {
      if (navigator.sendBeacon) {
        navigator.sendBeacon('/api/close', '');
      } else {
        fetch('/api/close', { method: 'POST', body: '[]', keepalive: true });
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
}());
