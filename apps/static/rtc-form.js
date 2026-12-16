// The same payload goes to the v1 command API for loopback and remote peers.
export function rtcPayload(config, action, model) {
  if (!['connect', 'start'].includes(action)) return {};
  const provider = config.rtcProvider || 'mock';
  const payload = {action_schema:'sonic-rtc-v1', provider};
  if (provider === 'groot') {
    if (!model.supports_targets) throw Error('工作台尚未加载地址配置功能，请更新服务并刷新页面');
    const location = config.rtcLocation || 'local';
    if (!['local','remote'].includes(location)) throw Error('请选择本地或远程');
    const host = location === 'local' ? '127.0.0.1' : (config.rtcHost || '').trim().toLowerCase();
    const port = String(config.rtcPort || model.default_port || '');
    if (!/^\d{1,5}$/.test(port) || +port < 1 || +port > 65535) throw Error('请输入 1 到 65535 之间的整数端口');
    if (location === 'remote') {
      const parts = host.split('.');
      if (!host || host.length>253 || parts.some(p=>!/^([a-z0-9]|[a-z0-9][a-z0-9-]{0,61}[a-z0-9])$/.test(p)))
        throw Error('请输入推理机 IPv4 或主机名，不含协议、路径或端口');
      if (host==='localhost' || host.endsWith('.localhost') ||
          (/^[0-9.]+$/.test(host) && (parts.length!==4 || parts.some(p=>String(+p)!==p || +p>255) ||
          ['0','127'].includes(parts[0]) || +parts[0]>=224 || host.startsWith('169.254.'))))
        throw Error('请使用有效的远程 IPv4 或主机名');
      if (!model.remote_allowed) throw Error('远程目标未授权或配置无效。请在 4070 的 RS_RTC_ALLOWED_TARGETS 中配置目标 IPv4:端口');
    }
    if (!model.remote_configured) throw Error('请在 4070 工作台服务环境中设置 RS_RTC_MODEL 和 RS_RTC_TOKEN');
    Object.assign(payload,{location,host,port:+port});
  } else if (provider !== 'mock') throw Error('未知模型来源');
  if (action==='start') {
    const task=(config.prompt||'').trim(), episode=String(config.rtcEpisode||0);
    if (!task || task.length>512) throw Error('请填写 1 至 512 字的任务指令');
    if (!/^\d+$/.test(episode) || !Number.isSafeInteger(+episode)) throw Error('片段编号必须是非负整数');
    Object.assign(payload,{task,dataset:(config.rtcDataset||'').trim(),episode:+episode});
  }
  return payload;
}

export function rtcResult(m) {
  const label = m.mock ? '模拟策略' : m.fixture ? '协议测试服务' : 'GR00T';
  const state = {connecting:'正在连接',ready:'握手通过 · 已断开',running:'隔离仿真中',failed:'失败',stopped:'已停止',completed:'仿真完成'}[m.state];
  return state ? label+' · '+state : '尚未连接';
}
