"use strict";
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
let state = {jobs: [], view: 'download', filter: 'all', bootstrap: null, connected: false};
let toastTimer, socket, reconnectTimer, lastSignature = '';
const browserClientId = crypto.randomUUID();
let leaving = false;
async function browserHeartbeat(){if(state.bootstrap&&!leaving)await api('/api/browser/heartbeat','POST',{client_id:browserClientId});}
window.addEventListener('pagehide',()=>{
 leaving=true;clearTimeout(reconnectTimer);
 if(state.bootstrap)fetch('/api/browser/close',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json','X-CSRF-Token':state.bootstrap.csrf},body:JSON.stringify({client_id:browserClientId})}).catch(()=>{});
 socket?.close();
});
window.addEventListener('pageshow',event=>{if(event.persisted){leaving=false;browserHeartbeat().then(connect).catch(()=>{});}});
const activeStates = new Set(['pending','inspecting','queued','downloading','processing','retry_wait']);
const labels = {pending:'Chờ phân tích',inspecting:'Đang phân tích',ready:'Sẵn sàng',queued:'Chờ tải',downloading:'Đang tải',processing:'Xử lý file',completed:'Hoàn tất',failed:'Có lỗi',canceled:'Đã hủy',waiting_auth:'Cần phiên truy cập',retry_wait:'Chờ thử lại'};
const names = {douyin:'Douyin',tiktok:'TikTok',youtube:'YouTube',facebook:'Facebook',instagram:'Instagram',bilibili:'Bilibili'};
const escape = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = name => `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
function size(bytes) {if(!bytes)return '0 B'; const i=Math.min(3,Math.floor(Math.log(bytes)/Math.log(1024)));return (bytes/1024**i).toFixed(i?1:0)+' '+['B','KB','MB','GB'][i];}
function duration(sec) {if(!sec)return ''; return Math.floor(sec/60)+':'+String(Math.floor(sec%60)).padStart(2,'0');}
function toast(text,error=false){const el=$('#toast');el.textContent=text;el.classList.toggle('error',error);el.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.hidden=true,6500);}
async function api(url,method='GET',data) {
 const options={method,headers:{'Content-Type':'application/json'}};
 if(state.bootstrap) options.headers['X-CSRF-Token']=state.bootstrap.csrf;
 if(data!==undefined)options.body=JSON.stringify(data);
 const response=await fetch(url,options);
 const result=await response.json();
 if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:'Yêu cầu chưa hợp lệ. Hãy kiểm tra nội dung và thử lại.');
 return result;
}
function view(name) {
 state.view=name;$$('.view').forEach(el=>el.hidden=el.id!==`view-${name}`);
 $$('.nav-item').forEach(el=>{el.classList.toggle('active',el.dataset.view===name);if(el.dataset.view===name)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current');});
 $('#breadcrumb').textContent={download:'Tải video',queue:'Hàng đợi',history:'Lịch sử',settings:'Cài đặt'}[name];
 if(name==='settings')renderSettings();renderJobs();
}
document.addEventListener('click',event=>{const el=event.target.closest('[data-view]');if(el){event.preventDefault();view(el.dataset.view);}});
function empty(title,text,kind='download'){return `<div class="empty"><div class="empty-symbol">${icon(kind)}</div><div><h3>${escape(title)}</h3><p>${escape(text)}</p></div></div>`;}
function qualityOptions(selected, heights) {
 return [['best','Tốt nhất'],['2160','2160p'],['1080','1080p'],['720','720p'],['480','480p'],['360','360p']].map(([value,label])=>`<option value="${value}" ${value===selected?'selected':''}>${label}</option>`).join('');
}
function jobHTML(j) {
 const busy=activeStates.has(j.state),error=['failed','waiting_auth'].includes(j.state);
 const title=j.title||`Video ${names[j.platform]||''}`;
 let actions='';
 if(j.state==='ready')actions=`<select class="job-quality" aria-label="Chất lượng tải" data-quality="${j.id}">${qualityOptions(j.quality)}</select><button class="button primary compact" data-action="start" data-id="${j.id}">${icon('download')}Tải video</button>`;
 if(busy||j.state==='ready')actions+=`<button class="button secondary compact" data-action="cancel" data-id="${j.id}">Hủy</button>`;
 if(['failed','waiting_auth','canceled'].includes(j.state))actions+=`<button class="button secondary compact" data-action="retry" data-id="${j.id}">Thử lại</button>`;
 if(j.state==='waiting_auth')actions+=`<button class="button secondary compact" data-view="settings">Thêm cookie</button>`;
 if(j.state==='completed'&&j.has_file)actions=`<button class="button secondary compact" data-action="preview" data-id="${j.id}">${icon('play')}Xem</button><a class="button primary compact" href="/api/jobs/${j.id}/file">${icon('download')}Lưu về máy</a>`;
 if(j.state==='completed'&&!j.has_file)actions='<span class="badge">Đã xóa file</span>';
 const meta=[names[j.platform],j.author,duration(j.duration),j.file_size?size(j.file_size):'',j.metadata?.engine_name].filter(Boolean);
 let message=j.message;
 if(j.state==='downloading')message=[j.total?Math.round(j.progress)+'%':'Đang nhận dữ liệu',size(j.downloaded)+(j.total?' / '+size(j.total):''),j.speed?size(j.speed)+'/s':'',j.eta?`còn ~${j.eta}s`:''].filter(Boolean).join(' · ');
 return `<article class="job" data-job="${j.id}"><div class="video-tile">${icon('play')}<span>${escape(names[j.platform])}</span></div><div class="job-body"><div class="job-top"><h3 title="${escape(j.title||j.url)}">${escape(title)}</h3><span class="badge ${j.state}">${escape(labels[j.state]||j.state)}</span></div><div class="job-meta">${meta.map(m=>`<span>${escape(m)}</span>`).join('')}</div>${busy?`<div class="progress-track"><div class="progress-bar ${['pending','inspecting','queued','retry_wait'].includes(j.state)||j.state==='downloading'&&!j.total?'indeterminate':''}" style="width:${Math.max(0,Math.min(100,j.progress))}%"></div></div>`:''}<div class="job-message ${error?'error':''}">${escape(message)}</div></div><div class="job-actions">${actions}</div></article>`;
}
function fillList(selector,jobs,title,text,kind) {
 // Avoid replacing a quality picker while the user is interacting with it.
 const root=$(selector);if(root.contains(document.activeElement)&&document.activeElement.tagName==='SELECT')return;
 const selections=new Map([...root.querySelectorAll('[data-quality]')].map(s=>[s.dataset.quality,s.value]));
 root.innerHTML=jobs.length?jobs.map(jobHTML).join(''):empty(title,text,kind);
 root.querySelectorAll('[data-quality]').forEach(s=>{if(selections.has(s.dataset.quality))s.value=selections.get(s.dataset.quality);});
}
function renderJobs() {
 const jobs=state.jobs,active=jobs.filter(j=>activeStates.has(j.state)),ready=jobs.filter(j=>j.state==='ready'),completed=jobs.filter(j=>j.state==='completed'),errors=jobs.filter(j=>['failed','waiting_auth'].includes(j.state));
 $('#queue-count').textContent=active.length+ready.length;
 $('#recent-count').textContent=jobs.length;
 fillList('#recent-jobs',jobs.slice(0,5),'Chưa có video nào. Bắt đầu với một đường dẫn nhé.','Video của bạn sẽ xuất hiện ở đây sau khi thêm link.');
 $('#queue-stats').innerHTML=[['Đang xử lý',active.length],['Chờ bạn chọn',ready.length],['Đã hoàn tất',completed.length],['Cần chú ý',errors.length]].map(([label,value])=>`<div class="stat"><span>${label}</span><strong>${value}</strong></div>`).join('');
 const filtered=state.filter==='active'?active:state.filter==='ready'?ready:state.filter==='error'?errors:jobs;
 fillList('#queue-jobs',filtered,'Hàng đợi đang trống','Thêm link ở mục Tải video để bắt đầu.','queue');
 const q=$('#history-search').value.toLowerCase().trim();
 fillList('#history-jobs',completed.filter(j=>`${j.title} ${names[j.platform]} ${j.author}`.toLowerCase().includes(q)),q?'Không tìm thấy video phù hợp':'Thư viện đang chờ video đầu tiên',q?'Thử một từ khóa khác.':'Các video tải hoàn tất sẽ xuất hiện tại đây.','folder');
 $('#start-all').disabled=!ready.length;
}
async function refreshJobs(){state.jobs=await api('/api/jobs');renderJobs();}
function renderSettings(){
 const b=state.bootstrap;if(!b)return;
 $('#setting-quality').value=b.settings.quality;$('#setting-concurrency').value=b.settings.concurrency;$('#setting-engine').value=b.settings.engine;
 const e=b.environment;
 $('#environment').innerHTML=[['Phiên bản','LinkFlow '+e.version],['yt-dlp',e.yt_dlp],['F2 · Douyin',e.f2?'Đã cài':'Chưa cài'],['FFmpeg',e.ffmpeg?'Đã sẵn sàng':'Chưa tìm thấy'],['FFprobe',e.ffprobe?'Đã sẵn sàng':'Chưa tìm thấy'],['Thư mục trên máy chạy app',e.download_directory]].map(([key,value])=>`<div><dt>${escape(key)}</dt><dd>${escape(value)}</dd></div>`).join('');
 renderCookieStatus();
 refreshGuestStatus();
 refreshCleanup();
}
async function refreshCleanup(){
 const button=$('#cleanup-files');
 try{const info=await api('/api/cleanup/downloaded');$('#cleanup-status').textContent=info.files||info.folders?`${info.videos} video đã tải · ${info.files} file · ${size(info.bytes)} có thể xóa.`:'Không có video hoặc dữ liệu rác cần xóa.';button.disabled=!(info.files||info.folders);if(info.errors)$('#cleanup-status').textContent+=' Một số thư mục chưa kiểm tra được.';}
 catch{$('#cleanup-status').textContent='Chưa kiểm tra được dữ liệu rác. Mở lại Cài đặt để thử lại.';button.disabled=true;}
}
$('#cleanup-files').addEventListener('click',async()=>{
 const button=$('#cleanup-files'),original=button.innerHTML;button.disabled=true;button.textContent='Đang dọn…';
 try{const result=await api('/api/cleanup/downloaded','POST');const message=`Đã xóa ${result.videos} video và dọn ${result.files} file, giải phóng ${size(result.bytes)}.`+(result.errors?' Một số file đang bị khóa; bạn có thể thử dọn lại sau.':'');await refreshJobs();await refreshCleanup();$('#cleanup-status').textContent=message;toast(message);}
 catch(e){$('#cleanup-status').textContent='Chưa dọn được dữ liệu rác. Bạn có thể thử lại.';toast(e.message,true);button.disabled=false;}
 finally{button.innerHTML=original;}
});
function renderCookieStatus(){
 const platform=$('#cookie-platform').value;
 const saved=state.bootstrap?.sessions[platform]?.saved;
 const guest=state.bootstrap?.douyin_guest;
 $('#cookie-status').textContent=platform==='douyin'
  ? (guest?.message||'App sẽ tự thử phiên khách khi bạn dán link Douyin.')+(saved?' Bạn cũng đã lưu phiên tài khoản dự phòng.':' Chưa lưu cookie tài khoản; bạn vẫn có thể thử tải video công khai.')
  : saved?'Đã có phiên lưu trên máy. Bạn có thể cập nhật hoặc xóa phiên.':'Chưa lưu cookie cho nền tảng này.';
}
async function refreshGuestStatus(){
 try{state.bootstrap.douyin_guest=await api('/api/douyin/guest');renderCookieStatus();}catch{}
}
$('#cookie-platform').addEventListener('change',()=>{$('#cookie-text').value='';renderCookieStatus();});
$('#clear-input').addEventListener('click',()=>{$('#urls').value='';$('#urls').focus();});
$('#add-form').addEventListener('submit',async event=>{
 event.preventDefault();const buttons=[...event.currentTarget.querySelectorAll('[type=submit]')];const submitted=event.submitter,original=submitted?.innerHTML;buttons.forEach(b=>b.disabled=true);if(submitted)submitted.textContent='Đang thêm…';event.currentTarget.setAttribute('aria-busy','true');
 try{const result=await api('/api/jobs','POST',{text:$('#urls').value,quality:$('#quality').value,engine:$('#engine').value,auto_start:event.submitter?.dataset.mode==='download'});
 const count=result.added.filter(j=>j.created).length,duplicates=result.added.length-count;
 if(result.added.length){$('#urls').value='';await refreshJobs();toast([count?`Đã thêm ${count} video.`:'',duplicates?`${duplicates} link đã có trong hàng đợi.`:'',result.errors.length?`${result.errors.length} link chưa hỗ trợ.`:''].filter(Boolean).join(' '));}
 else toast(result.errors[0]?.message||'Chưa thêm được link.',true);
 }catch(e){toast(e.message,true);}finally{buttons.forEach(b=>b.disabled=false);if(submitted)submitted.innerHTML=original;$('#add-form').removeAttribute('aria-busy');}
});
document.addEventListener('click',async event=>{
 const button=event.target.closest('[data-action]');if(!button)return;
 const {action,id}=button.dataset;
 if(action==='preview'){$('#preview-video').src=`/api/jobs/${id}/file?preview=true`;$('#preview-dialog').showModal();return;}
 button.disabled=true;
 try{const quality=button.closest('.job')?.querySelector('[data-quality]')?.value||state.bootstrap.settings.quality;await api(`/api/jobs/${id}/${action}`,'POST',action==='start'?{quality}:{});await refreshJobs();}
 catch(e){toast(e.message,true);}finally{button.disabled=false;}
});
$('#queue-tabs').addEventListener('click',event=>{const b=event.target.closest('[data-filter]');if(!b)return;state.filter=b.dataset.filter;$$('#queue-tabs button').forEach(el=>el.classList.toggle('active',el===b));renderJobs();});
$('#history-search').addEventListener('input',renderJobs);
$('#start-all').addEventListener('click',async()=>{const button=$('#start-all');button.disabled=true;try{for(const j of state.jobs.filter(j=>j.state==='ready'))await api(`/api/jobs/${j.id}/start`,'POST',{quality:j.quality});await refreshJobs();}catch(e){toast(e.message,true);}finally{button.disabled=false;}});
$('#settings-form').addEventListener('submit',async event=>{event.preventDefault();try{const data=await api('/api/settings','PATCH',{quality:$('#setting-quality').value,concurrency:Number($('#setting-concurrency').value),engine:$('#setting-engine').value});state.bootstrap.settings=data;$('#quality').value=data.quality;$('#engine').value=data.engine;toast('Đã lưu tùy chọn.');}catch(e){toast(e.message,true);}});
$('#cookie-form').addEventListener('submit',async event=>{event.preventDefault();const text=$('#cookie-text').value.trim();if(!text){toast('Hãy dán cookie trước khi lưu.',true);return;}try{const result=await api(`/api/sessions/${$('#cookie-platform').value}`,'PUT',{text});state.bootstrap.sessions=result.sessions;$('#cookie-text').value='';renderCookieStatus();toast('Đã lưu phiên mã hóa. Bạn có thể thử lại tác vụ đang chờ cookie.');}catch(e){toast(e.message,true);}});
$('#remove-cookie').addEventListener('click',async()=>{try{const result=await api(`/api/sessions/${$('#cookie-platform').value}`,'DELETE');state.bootstrap.sessions=result.sessions;$('#cookie-text').value='';renderCookieStatus();toast('Đã xóa phiên của nền tảng đang chọn.');}catch(e){toast(e.message,true);}});
function closePreview(){$('#preview-video').pause();$('#preview-video').removeAttribute('src');$('#preview-video').load();}
$('#close-preview').addEventListener('click',()=>$('#preview-dialog').close());$('#preview-dialog').addEventListener('close',closePreview);
function connect(){
 if(leaving)return;
 clearTimeout(reconnectTimer);socket=new WebSocket(`${location.protocol==='https:'?'wss:':'ws:'}//${location.host}/ws/jobs`);
 socket.onopen=()=>{socket.send(JSON.stringify({token:state.bootstrap.csrf,client_id:browserClientId}));state.connected=true;$('#connection').classList.remove('offline');$('#connection').innerHTML='<span class="status-dot"></span>Sẵn sàng';refreshJobs().catch(()=>{});};
 socket.onmessage=event=>{const data=JSON.parse(event.data);if(Array.isArray(data)){state.jobs=data;renderJobs();}};
 socket.onclose=()=>{state.connected=false;if(leaving)return;$('#connection').classList.add('offline');$('#connection').innerHTML='<span class="status-dot"></span>Đang kết nối lại';reconnectTimer=setTimeout(async()=>{try{state.bootstrap=await api('/api/bootstrap');await browserHeartbeat();connect();}catch{socket.onclose();}},4000);};
}
async function init(){try{state.bootstrap=await api('/api/bootstrap');await browserHeartbeat();$('#quality').value=state.bootstrap.settings.quality;$('#engine').value=state.bootstrap.settings.engine;renderSettings();await refreshJobs();connect();}catch(e){$('#connection').textContent='Chưa kết nối được';toast('Không kết nối được app. Kiểm tra server Python và tải lại trang.',true);}}
// HTTP fallback preserves useful progress if WebSocket is temporarily unavailable.
setInterval(()=>{if(!state.connected&&!leaving){browserHeartbeat().catch(()=>{});refreshJobs().catch(()=>{});}},5000);
init();
