(() => {
  const el = id => document.getElementById(id);
  let connected = false, busy = false, running = false, polling = false;
  const sizes = {smoke: 5, development: 150, holdout: 300, all: 450};
  const fields = {base_url: 'run-base', candidate_model: 'run-candidate', judge_model: 'run-judge',
    dataset: 'run-dataset', knowledge_mode: 'run-knowledge', repeat: 'run-repeat', concurrency: 'run-concurrency'};

  async function api(path, data) {
    const response = await fetch('/api/' + path, data === undefined ? {cache: 'no-store'} : {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Eval-UI': '1'},
      body: JSON.stringify(data), cache: 'no-store'
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '本机服务请求失败');
    return result;
  }

  function feedback(message, error = false) {
    el('run-feedback').textContent = message;
    el('run-feedback').style.color = error ? '#a12c31' : '#24558a';
  }

  function buttons() {
    el('run-fields').disabled = busy || running || !connected;
    for (const id of ['run-start', 'run-save', 'run-check']) el(id).disabled = busy || running || !connected;
    el('run-stop').disabled = busy || !running;
    el('rejudge-source').disabled = busy || running || !connected;
    el('run-rejudge').disabled = busy || running || !connected || !el('rejudge-source').value;
  }

  async function loadExperiments() {
    try {
      const previous = el('rejudge-source').value;
      const experiments = (await api('experiments')).filter(experiment => experiment.eligible_count > 0);
      el('rejudge-source').replaceChildren();
      for (const experiment of experiments) {
        const option = document.createElement('option');
        option.value = experiment.eval_id;
        option.textContent = `${experiment.eval_id} · ${experiment.count} 条 · ${experiment.eligible_count} 条裁判格式异常`;
        el('rejudge-source').append(option);
      }
      if (!experiments.length) {
        const option = document.createElement('option');
        option.value = ''; option.textContent = '没有可仅重判的裁判格式异常';
        el('rejudge-source').append(option);
      } else if (experiments.some(experiment => experiment.eval_id === previous)) el('rejudge-source').value = previous;
      buttons();
    } catch {feedback('历史实验读取失败，请刷新页面。', true);}
  }

  function updateEstimate() {
    const count = sizes[el('run-dataset').value] * Number(el('run-repeat').value || 1);
    el('run-estimate').textContent = `本轮计划 ${count} 次任务；每次可能多轮调用被测模型，并调用裁判，按厂商规则计费。`;
  }

  function fill(config) {
    for (const [key, id] of Object.entries(fields)) el(id).value = config[key];
    el('run-key').value = '';
    el('key-status').textContent = config.key_configured ? '已保存公共密钥；留空保留，填写新值则替换。' : '尚未配置公共密钥，请填写后保存。';
    el('connection-status').textContent = '已连接本机服务 · 配置来自 config/eval.local.toml';
    connected = true;
    updateEstimate();
    buttons();
  }

  async function save() {
    if (!el('run-form').reportValidity()) throw new Error('请补齐配置字段');
    const values = {};
    for (const [key, id] of Object.entries(fields)) values[key] = ['repeat', 'concurrency'].includes(key) ? Number(el(id).value) : el(id).value.trim();
    values.api_key = el('run-key').value.trim();
    fill(await api('config', values));
  }

  function render(status) {
    running = status.state === 'running';
    const labels = {idle: '尚未启动', running: '评测进行中', finished: '本轮已结束', failed: '评测执行出错', cancelled: '评测已停止'};
    const counts = status.counts || {};
    el('run-progress').max = status.total || 5;
    el('run-progress').value = status.completed || 0;
    el('run-status').textContent = `${status.kind === 'rejudge' ? '仅裁判重判 · ' : ''}${labels[status.state] || status.state} · 已完成 ${status.completed || 0} / ${status.total || 0} 次任务` +
      ` · 通过 ${counts.pass || 0} · 未通过 ${counts.fail || 0} · 待复核 ${counts.needs_review || 0} · 执行错误 ${counts.error || 0}` +
      (status.state === 'failed' ? '。请检查模型配置与本地运行环境。' : '');
    if (status.result_url) {
      el('run-result').href = status.result_url;
      el('run-result').textContent = status.kind === 'rejudge' ? '下载重判对照与错误详情（CSV） ↗' : '查看本轮评测结果 ↗';
    } else {
      el('run-result').href = 'http://127.0.0.1:15500/evals';
      el('run-result').textContent = '查看历史评测结果 ↗';
    }
    buttons();
  }

  async function operation(action) {
    if (busy) return;
    busy = true; buttons();
    try {
      if (action !== 'stop') await save();
      if (action === 'save') feedback('已保存到本地配置文件。');
      if (action === 'check') feedback((await api('check', {})).message);
      if (action === 'start') {render(await api('start', {})); feedback('评测已启动，可以留在本页查看进度。');}
      if (action === 'stop') {render(await api('stop', {})); feedback('已停止；已完成的结果会保留，停止不会撤销已发出的模型请求。');}
      if (action === 'rejudge') {
        if (!el('rejudge-source').value) throw new Error('请选择有裁判格式异常的实验');
        render(await api('rejudge', {eval_id: el('rejudge-source').value}));
        feedback('仅裁判重判已启动，不会调用被测模型或重放工具；新结果独立保存。');
      }
    } catch (error) {feedback(error.message, true);}
    finally {busy = false; buttons();}
  }

  el('run-form').onsubmit = event => {event.preventDefault(); operation('start');};
  for (const action of ['save', 'check', 'stop', 'rejudge']) el('run-' + action).onclick = () => operation(action);
  el('rejudge-source').onchange = buttons;
  el('run-dataset').onchange = updateEstimate;
  el('run-repeat').oninput = updateEstimate;

  async function poll() {
    if (polling || document.hidden) return;
    polling = true;
    try {const wasRunning = running; render(await api('status')); if (wasRunning && !running) loadExperiments();}
    catch {feedback('本机执行服务暂时不可用，请重新打开“打开评测页面.command”。', true);}
    finally {polling = false;}
  }

  buttons();
  api('config').then(config => {fill(config); poll(); loadExperiments();}).catch(() => {
    el('connection-status').textContent = '未连接本机执行服务。请双击测试包中的“打开评测页面.command”。';
    buttons();
  });
  setInterval(poll, 1500);
})();
