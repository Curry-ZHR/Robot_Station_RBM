'use strict';
const $ = id => document.getElementById(id);
async function checks() {
  const info = await (await fetch('/healthz')).json();
  $('version').textContent = 'Desktop ' + info.version;
  $('checks').replaceChildren();
  for (const [label, value] of [
    ['系统', info.os], ['架构', info.arch], ['Python', info.python],
    ['可用空间', info.disk_gib + ' GiB'], ['G1 资源', info.joints + ' 关节 · ' + info.meshes + ' 网格'],
    ['演示视频', info.videos + ' / 3']
  ]) {
    const row = document.createElement('div');
    for (const [tag, text] of [['dt', label], ['dd', value]]) {
      const element = document.createElement(tag);
      element.textContent = text;
      row.append(element);
    }
    $('checks').append(row);
  }
}
checks().catch(() => { $('checks').textContent = '自检读取失败，请刷新或运行 robot-station status'; });

const episodes = new Map();
let videos = [];
function pause() {
  videos.forEach(video => video.pause());
  $('play').textContent = '播放';
}
function clearVideos() {
  pause();
  videos.forEach(video => URL.revokeObjectURL(video.src));
  videos = [];
  $('views').replaceChildren();
  $('controls').hidden = true;
  $('seek').value = 0;
  $('clock').textContent = '0.00 s';
}
function selectEpisode() {
  clearVideos();
  const files = episodes.get($('episode').value);
  if (!files || files.length > 3) {
    $('message').textContent = '每段仅支持 1–3 个视角，请使用「选择视频」单独选取。';
    return;
  }
  $('message').textContent = '按最短一路时长回放，视频不会上传。';
  for (const file of files) {
    const video = document.createElement('video');
    const figure = document.createElement('figure');
    const label = document.createElement('figcaption');
    label.textContent = (file.webkitRelativePath || file.name).split('/').slice(-2).join('/');
    video.muted = true;
    video.playsInline = true;
    video.preload = 'metadata';
    video.onerror = () => {
      if (!videos.includes(video)) return;
      pause();
      $('controls').hidden = true;
      $('message').textContent = '浏览器无法解码该视频，请尝试 H.264 MP4。';
    };
    video.onloadedmetadata = () => {
      if (!videos.includes(video) || !videos.every(v => !v.error && Number.isFinite(v.duration) && v.duration > 0)) return;
      $('seek').max = Math.min(...videos.map(v => v.duration));
      $('controls').hidden = false;
    };
    video.src = URL.createObjectURL(file);
    videos.push(video);
    figure.append(video, label);
    $('views').append(figure);
  }
  const first = videos[0];
  first.ontimeupdate = () => {
    if (first !== videos[0] || $('controls').hidden) return;
    const t = first.currentTime;
    $('seek').value = t;
    $('clock').textContent = t.toFixed(2) + ' s';
    if (t >= Number($('seek').max)) return pause();
    for (const other of videos.slice(1)) {
      if (Math.abs(other.currentTime - t) > 0.12) other.currentTime = t;
    }
  };
  for (const video of videos) video.onended = () => { if (videos.includes(video)) pause(); };
}
function load(input, folder) {
  clearVideos();
  episodes.clear();
  $('episode').replaceChildren();
  for (const file of input.files) {
    if (!/\.mp4$/i.test(file.name)) continue;
    const match = file.webkitRelativePath.match(/(?:^|\/)videos\/(chunk-\d+)\/[^/]+\/(episode_\d+)\.mp4$/i);
    if (folder && !match) continue;
    const key = folder ? match[1] + ' / ' + match[2] : 'MP4';
    if (!episodes.has(key)) episodes.set(key, []);
    episodes.get(key).push(file);
  }
  input.value = '';
  for (const name of [...episodes.keys()].sort()) $('episode').add(new Option(name, name));
  $('episode').hidden = episodes.size < 2;
  if (!episodes.size) {
    $('message').textContent = '未找到 videos/chunk-*/相机/episode_*.mp4，请检查文件夹或直接选择视频。';
    return;
  }
  selectEpisode();
}
$('folder').onclick = () => $('dir').click();
$('files').onclick = () => $('mp4').click();
$('dir').onchange = () => load($('dir'), true);
$('mp4').onchange = () => load($('mp4'), false);
$('episode').onchange = selectEpisode;
$('seek').oninput = () => videos.forEach(video => { video.currentTime = Number($('seek').value); });
$('play').onclick = async () => {
  if (!videos[0].paused) return pause();
  if (videos.some(video => video.ended) || Number($('seek').value) >= Number($('seek').max)) {
    videos.forEach(video => { video.currentTime = 0; });
  }
  try {
    await Promise.all(videos.map(video => video.play()));
    $('play').textContent = '暂停';
  } catch {
    pause();
    $('message').textContent = '播放未开始，请检查浏览器的播放权限或视频编码。';
  }
};
