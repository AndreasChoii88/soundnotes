'use strict';
const messages = {"import": {"en": "Import", "zh-CN": "导入"}, "library": {"en": "Library", "zh-CN": "资料库"}, "settings": {"en": "Settings", "zh-CN": "设置"}, "hero1": {"en": "Keep the lesson.", "zh-CN": "声音笔记"}, "hero2": {"en": "Find your focus.", "zh-CN": "记住你的声音"}, "subtitle": {"en": "Turn long recordings into words worth returning to.", "zh-CN": "将音频和视频转成值得回看的文字。"}, "drop": {"en": "Drop audio or video, or select one or more files.", "zh-CN": "拖入音频或视频，也可选择多个文件。"}, "importVideo": {"en": "Import video", "zh-CN": "导入视频"}, "importAudio": {"en": "Import audio", "zh-CN": "导入音频"}, "recent": {"en": "Recent", "zh-CN": "最近处理"}, "viewAll": {"en": "View all", "zh-CN": "查看全部"}, "footer": {"en": "Qwen API · Organize notes with your AI assistant.", "zh-CN": "千问 API · 配合 AI 助手整理笔记。"}, "librarySub": {"en": "Your recordings, ready to revisit.", "zh-CN": "你的录制内容，随时回来查看。"}, "importFile": {"en": "Import file", "zh-CN": "导入文件"}, "searchRecord": {"en": "Search recordings", "zh-CN": "搜索转写记录"}, "allFiles": {"en": "All files", "zh-CN": "全部文件"}, "complete": {"en": "Complete", "zh-CN": "已完成"}, "unfinished": {"en": "In progress / incomplete", "zh-CN": "处理中或未完成"}, "name": {"en": "Name", "zh-CN": "名称"}, "status": {"en": "Status", "zh-CN": "状态"}, "added": {"en": "Started", "zh-CN": "开始时间"}, "stored": {"en": "recordings · Stored on this device.", "zh-CN": "条记录 · 保存在本机。"}, "back": {"en": "← Back to Library", "zh-CN": "← 返回资料库"}, "playOriginal": {"en": "Open in your default media player", "zh-CN": "使用默认播放器打开"}, "api": {"en": "Qwen API", "zh-CN": "千问 API"}, "transcript": {"en": "Transcript", "zh-CN": "转写原文"}, "search": {"en": "Search", "zh-CN": "搜索"}, "copy": {"en": "Copy text", "zh-CN": "复制全文"}, "export": {"en": "Export", "zh-CN": "导出"}, "txt": {"en": "Plain text .txt", "zh-CN": "纯文本 .txt"}, "markdown": {"en": "Markdown .md", "zh-CN": "Markdown .md"}, "searchTranscript": {"en": "Search transcript, press Enter to jump", "zh-CN": "搜索原文，按回车跳转"}, "close": {"en": "Close", "zh-CN": "关闭"}, "accuracy": {"en": "Names and technical terms may need checking against the recording.", "zh-CN": "人名和专业术语可能存在误识别，请结合原音频或视频核实。"}, "openFolder": {"en": "Open folder", "zh-CN": "打开文件夹"}, "settingsSub": {"en": "A workspace that fits the way you learn.", "zh-CN": "按你的学习方式配置工作流。"}, "appearance": {"en": "Language", "zh-CN": "语言"}, "language": {"en": "Interface language", "zh-CN": "界面语言"}, "languageHelp": {"en": "Applies to the interface only. Your recordings stay in their original language.", "zh-CN": "只切换界面语言，不改变转写原文的语言。"}, "transcription": {"en": "Transcription", "zh-CN": "转写方式"}, "defaultMode": {"en": "Default mode", "zh-CN": "默认方式"}, "backend": {"en": "Backend", "zh-CN": "运行后端"}, "ffmpeg": {"en": "FFmpeg executable", "zh-CN": "FFmpeg 程序"}, "browse": {"en": "Browse", "zh-CN": "浏览"}, "endpoint": {"en": "API endpoint", "zh-CN": "接口地址"}, "keychainHelp": {"en": "Saved in macOS Keychain for this endpoint.", "zh-CN": "密钥按接口地址保存在 macOS 钥匙串，重开后自动读取。"}, "keychainSaved": {"en": "Settings saved. API key saved in macOS Keychain.", "zh-CN": "设置已保存，API 密钥已存入 macOS 钥匙串。"}, "keyPlaceholder": {"en": "Leave blank to keep the current key", "zh-CN": "留空沿用当前密钥"}, "save": {"en": "Save changes", "zh-CN": "保存设置"}, "check": {"en": "Check environment", "zh-CN": "检查环境"}, "connecting": {"en": "Connecting…", "zh-CN": "正在连接…"}, "noRecords": {"en": "No recordings yet. Import a file to get started.", "zh-CN": "尚无记录，请先导入文件。"}, "noMatches": {"en": "No matching recordings.", "zh-CN": "没有匹配的记录。"}, "batchSeparate": {"en": "Separate", "zh-CN": "分开"}, "batchMerge": {"en": "Merge", "zh-CN": "合并"}, "batchMergeFiles": {"en": "Merge transcripts", "zh-CN": "合并原文"}, "batchMergedFiles": {"en": "Merged files", "zh-CN": "合并文件"}, "batchOutput": {"en": "Batch output", "zh-CN": "批量转写输出方式"}, "batchTitle": {"en": "Transcription queue", "zh-CN": "转写队列"}, "batchStart": {"en": "Start batch transcription", "zh-CN": "开始批量转写"}, "batchRetry": {"en": "Retry failed files", "zh-CN": "重试失败文件"}, "batchDone": {"en": "Batch complete", "zh-CN": "批量转写完成"}, "batchPending": {"en": "Queued", "zh-CN": "待转写"}, "batchFailed": {"en": "Failed", "zh-CN": "失败"}, "batchFiles": {"en": "files complete", "zh-CN": "个文件已完成"}, "viewProgress": {"en": "View progress →", "zh-CN": "查看进度 →"}, "openTranscript": {"en": "Open transcript →", "zh-CN": "打开原文 →"}, "today": {"en": "Today", "zh-CN": "今天"}, "waiting": {"en": "Waiting for a file", "zh-CN": "等待导入"}, "ready": {"en": "Ready to transcribe", "zh-CN": "可以开始转写"}, "chooseFirst": {"en": "Import a recording to get started.", "zh-CN": "请先导入视频或音频。"}, "loadOnDemand": {"en": "Audio will be sent to the Qwen API when you start.", "zh-CN": "开始后会将音频发送到千问 API。"}, "done": {"en": "Transcription complete", "zh-CN": "转写完成"}, "extracting": {"en": "Extracting audio", "zh-CN": "正在提取音频"}, "transcribing": {"en": "Transcribing", "zh-CN": "正在转写"}, "preparing": {"en": "Preparing audio…", "zh-CN": "正在准备音频…"}, "incomplete": {"en": "Transcription incomplete", "zh-CN": "转写未完成"}, "retryHelp": {"en": "Completed chunks are saved. Resume to transcribe only the remaining chunks.", "zh-CN": "已完成分段已保存，继续转写只处理剩余分段。"}, "resume": {"en": "Resume transcription", "zh-CN": "继续转写"}, "start": {"en": "Start transcription", "zh-CN": "开始转写"}, "rerun": {"en": "Transcribe again", "zh-CN": "重新转写"}, "working": {"en": "Processing…", "zh-CN": "正在处理…"}, "emptyTitle": {"en": "Your words will appear here.", "zh-CN": "文字将在这里呈现。"}, "emptyReady": {"en": "Your recording is ready.", "zh-CN": "文件已就绪。"}, "emptyHelp": {"en": "Start transcription on the left. The text will appear here when ready.", "zh-CN": "点击左侧开始转写，完成后文字会显示在这里。"}, "waitHelp": {"en": "You can follow progress here while the recording is processed.", "zh-CN": "你可以留在此处查看处理进度。"}, "savedLocal": {"en": "Saved on this device", "zh-CN": "已保存到本机"}, "localOnly": {"en": "Transcripts stay on this device", "zh-CN": "原文保存在本机"}, "transcriptionEngine": {"en": "Transcription engine", "zh-CN": "转写引擎"}, "apiMode": {"en": "Qwen API", "zh-CN": "千问 API"}, "localMode": {"en": "Local MLX · experimental", "zh-CN": "本地 MLX · 试验版"}, "localModelFolder": {"en": "Local model folder", "zh-CN": "本地模型文件夹"}, "localExperimental": {"en": "Apple Silicon only. Local transcription avoids Qwen API charges but may be slower.", "zh-CN": "仅限 Apple 芯片。本机转写免千问 API 费用，但可能明显慢于云端。"}, "localReady": {"en": "Local model ready", "zh-CN": "本地模型就绪"}, "localMissing": {"en": "Set the local model folder", "zh-CN": "请配置本地模型"}, "localBilling": {"en": "Qwen3-ASR 0.6B · On this Mac", "zh-CN": "Qwen3-ASR 0.6B · 本机运行"}, "requireLocal": {"en": "Configure the local model folder in Settings first.", "zh-CN": "请先在设置中配置本地模型文件夹。"}, "apiReady": {"en": "API configured", "zh-CN": "API 已配置"}, "apiMissing": {"en": "API key required", "zh-CN": "需要 API 密钥"}, "apiBilling": {"en": "Qwen ASR · Usage-based billing", "zh-CN": "千问 ASR · 按量计费"}, "chars": {"en": "characters", "zh-CN": "字符"}, "chunks": {"en": "chunks", "zh-CN": "个分段"}, "seconds": {"en": "seconds", "zh-CN": "秒"}, "matches": {"en": "matches", "zh-CN": "处匹配"}, "copied": {"en": "Copied to clipboard.", "zh-CN": "已复制到剪贴板。"}, "copyFailed": {"en": "Could not copy. Please export the text instead.", "zh-CN": "复制失败，请导出文字保存。"}, "keySet": {"en": "A key is available.", "zh-CN": "当前环境已有密钥。"}, "keyMissing": {"en": "No key configured.", "zh-CN": "尚未配置密钥。"}, "keySession": {"en": "Keys entered here are used for this session only and never saved to config.", "zh-CN": "此处输入的密钥仅当前会话有效，不写入配置文件。"}, "settingsSaved": {"en": "Settings saved.", "zh-CN": "设置已保存。"}, "keySaved": {"en": "Settings saved. API key is available for this session only.", "zh-CN": "设置已保存，API 密钥仅当前会话有效。"}, "checking": {"en": "Checking…", "zh-CN": "正在检查…"}, "environmentReady": {"en": "Environment ready.", "zh-CN": "环境检查通过。"}, "confirmApi": {"en": "Transcribe again using the paid API? This will incur new usage charges.", "zh-CN": "重新调用付费 API 转写？这会产生新的 API 用量费用。"}, "requireKey": {"en": "Configure your API key in Settings first.", "zh-CN": "请先在设置中配置 API 密钥。"}, "exported": {"en": "Exported to: ", "zh-CN": "已导出到："}, "fileMissing": {"en": "Original file unavailable", "zh-CN": "原文件不可用"}, "segments": {"en": "completed", "zh-CN": "已完成"}, "deleteRecord": {"en": "Permanently delete transcript record", "zh-CN": "永久删除转写记录"}, "deleteBusy": {"en": "Available after transcription finishes", "zh-CN": "转写结束后可删除"}, "recordDeleted": {"en": "Transcript record deleted.", "zh-CN": "转写记录已删除。"}, "aiAccess": {"en": "AI integration", "zh-CN": "AI 接入"}, "defaultAgent": {"en": "Default AI", "zh-CN": "默认 AI"}, "promptSettings": {"en": "Prompts", "zh-CN": "提示词"}, "asrPrompt": {"en": "Transcription prompt", "zh-CN": "转写提示词"}, "asrPlaceholder": {"en": "Leave blank to use Qwen defaults", "zh-CN": "留空使用千问默认转写"}, "aiPrompt": {"en": "AI prompt", "zh-CN": "AI 提示词"}, "grokCommand": {"en": "Custom executable (optional)", "zh-CN": "自定义接入程序（可选）"}, "grokPlaceholder": {"en": "Leave blank unless you have a custom executable", "zh-CN": "一般留空；仅在使用自定义接入程序时填写"}, "grokHelp": {"en": "Copy POST to and the header from the Grok Bot routine named “Sound Notes 转写稿接入”. The key is a password; do not paste it into chat.", "zh-CN": "请从名为「Sound Notes 转写稿接入」的 Grok Bot 例行任务中复制地址（POST to）和密钥头。密钥请当密码保管，不要粘贴到聊天里。"},"grokWebhookUrl": {"en": "Routine webhook URL (POST to)", "zh-CN": "例行任务地址（POST to）"},"grokWebhookKey": {"en": "Routine key", "zh-CN": "例行任务密钥"},"grokKeyPlaceholder": {"en": "Leave blank to keep the current key", "zh-CN": "留空沿用当前密钥"},"grokKeySet": {"en": "A routine key is saved in macOS Keychain.", "zh-CN": "例行任务密钥已保存在 macOS 钥匙串。"},"grokKeyMissing": {"en": "Add the Grok Bot routine URL and key in Settings first.", "zh-CN": "请先在设置中填写例行任务地址和密钥。"},"grokAdvanced": {"en": "Advanced (optional custom executable)", "zh-CN": "高级选项（可选自定义接入程序）"}, "sendToAI": {"en": "Send to", "zh-CN": "交给"}, "aiRunning": {"en": "AI is organizing the transcript…", "zh-CN": "AI 正在整理转写稿…"}, "aiPublishing": {"en": "Importing to Feishu…", "zh-CN": "正在导入飞书…"}, "aiReady": {"en": "AI result ready", "zh-CN": "AI 处理完成"}, "openAiMarkdown": {"en": "Open Markdown", "zh-CN": "打开 Markdown"}, "openAiFeishu": {"en": "Open Feishu", "zh-CN": "打开飞书文档"}};
const $ = id => document.getElementById(id);
let state=null, language='en', page='home', loading=false, currentText='', chosenJob=null, toastTimer, batchOutput='separate';
const t = key => messages[key]?.[language] ?? key;
const icon=name=>{const s=document.createElementNS('http://www.w3.org/2000/svg','svg');const u=document.createElementNS(s.namespaceURI,'use');u.setAttribute('href','#i-'+name);s.append(u);return s;};
function toast(text){$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,6500);}
async function call(method,...args){if(!window.pywebview?.api)throw new Error(t('connecting'));return await window.pywebview.api[method](...args);}
const errorText=error=>error?.message || String(error);
function applyLanguage(value){language=value;document.documentElement.lang=value;document.querySelectorAll('[data-i18n]').forEach(el=>el.textContent=t(el.dataset.i18n));document.querySelectorAll('[data-placeholder]').forEach(el=>el.placeholder=t(el.dataset.placeholder));document.querySelectorAll('[data-title]').forEach(el=>el.title=t(el.dataset.title));$('language').value=value;$('history').dataset.key='';$('recent').dataset.key='';renderText();}
function setPage(value){page=value;for(const id of ['home','library','workspace','settings'])$(id).hidden=id!==value;for(const [id,target] of [['nav-import','home'],['nav-history','library'],['nav-settings','settings']])$(id).classList.toggle('active',value===target || target==='library'&&value==='workspace');window.scrollTo(0,0);}
function friendlyTime(seconds) {
    if (!seconds || !Number.isFinite(seconds)) return '—';
    const date = new Date(seconds * 1000);
    if (Number.isNaN(date.getTime())) return '—';
    const day = language === 'zh-CN'
        ? `${date.getMonth() + 1}月${date.getDate()}日`
        : date.toLocaleDateString(language, {month: 'short', day: 'numeric'});
    const two = n => String(n).padStart(2, '0');
    return `${day} ${two(date.getHours())}:${two(date.getMinutes())}`;
}
function renderHistory(items) {
    const progress = state.progress;
    const activeId = progress.job_id || state.job_id;
    const merge = state.busy && state.active_merge;
    if (merge) {
        const children = new Set(state.batch.filter(item => item.merge_run).map(item => item.job_id));
        items = items.filter(item => !children.has(item.id));
    }
    const active = state.busy && state.source ? {
        id: activeId,
        active: true,
        kind: state.preview.kind,
        name: merge ? merge.name : state.name,
        status: progress.stage,
        time: merge ? merge.time : items.find(item => item.id === activeId)?.time,
        detail: progress.total
            ? `${progress.done} / ${progress.total} ${t('segments')}`
            : t(progress.stage === 'extracting' ? 'extracting' : 'preparing'),
    } : null;
    const records = active ? [active, ...items.filter(item => item.id !== activeId)] : items;
    const query = $('library-query').value.trim().toLocaleLowerCase();
    const filter = $('library-filter').value;
    const library = records.filter(item => {
        const matchesQuery = item.name.toLocaleLowerCase().includes(query);
        const matchesStatus = filter === 'all' || (filter === 'complete') === (item.status === 'complete');
        return matchesQuery && matchesStatus;
    });

    for (const [id, rows] of [['history', library], ['recent', records.slice(0, 1)]]) {
        const holder = $(id);
        const key = JSON.stringify(rows) + language + state.busy;
        if (holder.dataset.key === key) continue;
        holder.dataset.key = key;
        const restoreFocus = holder.contains(document.activeElement)
            ? document.activeElement.dataset.record : undefined;
        holder.replaceChildren();
        if (!rows.length) {
            const empty = document.createElement('p');
            empty.className = 'history-empty';
            empty.textContent = t(records.length ? 'noMatches' : 'noRecords');
            holder.append(empty);
        }
        for (const item of rows) {
            const row = document.createElement('div');
            row.className = 'history-item';
            const locked = ['extracting', 'transcribing', 'preparing'].includes(item.status);
            const openDisabled = state.busy && !item.active;
            row.classList.toggle('unavailable', openDisabled);
            const name = document.createElement('span');
            name.className = 'history-name';
            const label = document.createElement('span');
            label.textContent = item.name;
            name.append(icon(item.kind === 'audio' ? 'audio' : 'video'), label);
            const status = document.createElement('span');
            status.className = 'history-status' + (item.status === 'complete' ? ' complete' : '');
            status.textContent = item.active ? item.detail : t(
                item.status === 'complete' ? 'complete'
                    : ['extracting', 'transcribing', 'preparing'].includes(item.status) ? 'working' : 'incomplete'
            );
            const date = document.createElement('span');
            date.className = 'history-date';
            date.textContent = friendlyTime(item.time);
            if (date.textContent !== '—') {
                date.title = t('added') + ' · ' + new Date(item.time * 1000).toLocaleString(language, {hourCycle: 'h23'});
            }
            const controls = document.createElement('div');
            controls.className = 'history-controls';
            const remove = document.createElement('button');
            remove.type = 'button';
            remove.className = 'history-delete';
            remove.disabled = state.busy || locked || !item.id;
            remove.title = remove.disabled ? t('deleteBusy') : t('deleteRecord');
            remove.setAttribute('aria-label', `${t('deleteRecord')} · ${item.name}`);
            const trash = icon('trash');
            trash.setAttribute('aria-hidden', 'true');
            remove.append(trash);
            remove.onclick = async event => {
                event.stopPropagation();
                if (remove.disabled || state.busy) return;
                remove.disabled = true;
                try {
                    render(await call('delete_job', item.id));
                    toast(t('recordDeleted'));
                } catch (error) {
                    remove.disabled = state.busy;
                    toast(errorText(error));
                }
            };

            const action = document.createElement('button');
            action.type = 'button';
            action.className = 'open-label';
            action.disabled = openDisabled;
            action.dataset.record = item.active ? 'active' : item.id;
            action.textContent = t(item.active ? 'viewProgress' : 'openTranscript');
            controls.append(remove, action);
            row.append(name, status, date, controls);
            row.onclick = async event => {
                if (openDisabled || event.target.closest('.history-delete')) return;
                if (item.active) {
                    // The workspace already shows the active selection and is refreshed in the background.
                    setPage('workspace');
                    return;
                }
                try {
                    render(await call('select_job', item.id), true);
                    setPage('workspace');
                } catch (e) {
                    toast(errorText(e));
                }
            };
            holder.append(row);
            if (restoreFocus === action.dataset.record && !action.disabled) action.focus({preventScroll: true});
        }
    }
    $('history-count').textContent = records.length;
}
function retryDetail(retry) {
    const seconds = Math.max(0, Math.ceil(Number(retry.delay) || 0));
    const attempt = Number(retry.attempt) || 1;
    const maximum = Number(retry.max_retries) || 2;
    return language === 'zh-CN'
        ? `连接波动，${seconds} 秒后重试… 第 ${attempt}/${maximum} 次`
        : `Connection interrupted. Retrying in ${seconds}s… ${attempt}/${maximum}`;
}
function render(next,reset=false){if(reset)batchOutput='separate';state=next;if(next.language!==language)applyLanguage(next.language);if(reset||chosenJob!==next.job_id){chosenJob=next.job_id;$('document-scroll').scrollTop=0;}$('file-name').textContent=next.name||t('waiting');$('file-name').title=next.name||'';$('file-info').textContent=next.record.merged?`${next.record.sources.length} · ${t('batchMergedFiles')}`:next.source?(next.preview.duration?next.preview.duration+' · ':'')+next.name.split('.').pop().toUpperCase():t('chooseFirst');$('preview').hidden=!!next.record.merged;$('preview').disabled=!next.preview.exists;$('preview').setAttribute('aria-label',t('playOriginal'));$('preview-icon').setAttribute('href',next.preview.kind==='audio'?'#i-audio':'#i-video');$('poster').hidden=!next.preview.poster;if(next.preview.poster&&$('poster').src!==next.preview.poster)$('poster').src=next.preview.poster;$('duration').textContent=next.preview.exists?(next.preview.duration||t('playOriginal')):t('fileMissing');const complete=next.record.status==='complete';const incomplete=!next.busy&&(!!next.error||next.record.status==='incomplete');let title=next.source?'ready':'waiting',detail=next.source?t('loadOnDemand'):t('chooseFirst');if(complete){title='done';detail=`${next.record.chunk_count||0} ${t('chunks')} · ${Math.max(0,(next.record.finished_at||0)-(next.record.started_at||0))} ${t('seconds')}`;}if(next.busy){title=next.progress.stage==='extracting'?'extracting':'transcribing';detail=next.progress.total?`${next.progress.done} / ${next.progress.total} ${t('segments')}`:t('preparing');}if(next.busy&&next.progress.retry){detail+=' · '+retryDetail(next.progress.retry);}if(incomplete){title='incomplete';detail=(next.progress.total?`${next.progress.done} / ${next.progress.total} ${t('segments')} · `:'')+t('retryHelp');}$('status-title').textContent=t(title);$('status-detail').textContent=detail;$('status-symbol').className='status-symbol'+(complete?' complete':'');$('status-symbol').replaceChildren(icon(next.busy?'refresh':complete?'check':'info'));$('progress').hidden=!next.busy;if(next.busy&&next.progress.total)$('progress').value=next.progress.done/next.progress.total*100;else $('progress').removeAttribute('value');$('start').hidden=!!next.record.merged;$('start').disabled=next.busy||!next.source||!!next.record.merged;$('start').textContent=t(next.busy?'working':complete?'rerun':incomplete?'resume':'start');$('error').hidden=!next.error;$('error').textContent=next.error;for(const id of ['import','import-video','import-audio','library-import','empty-import','nav-settings'])$(id).disabled=next.busy;document.querySelectorAll('[data-browse]').forEach(el=>el.disabled=next.busy);const hasText=!!next.text;$('empty').hidden=hasText;$('transcript').hidden=!hasText;$('accuracy-note').hidden=!hasText;$('empty-import').hidden=!!next.source;$('empty').querySelector('h2').textContent=t(next.busy?'working':next.source?'emptyReady':'emptyTitle');$('empty').querySelector('p').textContent=t(next.busy?'waitHelp':next.source?'emptyHelp':'chooseFirst');if(currentText!==next.text){currentText=next.text;renderText();}$('char-count').textContent=hasText?Array.from(next.text.trim()).length.toLocaleString(language)+' '+t('chars'):'';for(const id of ['copy','export-txt','export-md'])$(id).disabled=!hasText;$('open-folder').disabled=!next.job_id;$('save-state').textContent=t(hasText?'savedLocal':'localOnly');const ready=next.mode==='local'?next.local_ready:next.api_ready;$('model-status').textContent=t(next.busy?'working':next.mode==='local'?(ready?'localReady':'localMissing'):(ready?'apiReady':'apiMissing'));$('model-dot').classList.toggle('pending',next.busy||!ready);$('model-name').textContent=t(next.mode==='local'?'localBilling':'apiBilling');renderHistory(next.history);renderBatch(next);renderAgent(next);}
const agentLabels = {alma: 'Alma', codex: 'Codex', dsh: 'DeepSeek Harness', grok: 'Grok Bot'};

function renderAgent(next) {
    const result = next.ai_result;
    const pending = ['running', 'publishing'].includes(result.status);
    const button = $('handoff');
    button.textContent = `${t('sendToAI')} ${agentLabels[next.agent]}`;
    button.disabled = next.busy || next.record.status !== 'complete' || pending
        || result.status === 'publication_unconfirmed' || (result.status === 'complete' && next.ai_current);
    const status = $('ai-status');
    status.textContent = result.error || t({
        running: 'aiRunning', publishing: 'aiPublishing', complete: 'aiReady'
    }[result.status] || '');
    status.hidden = !status.textContent;
    $('ai-markdown').hidden = !result.markdown;
    $('ai-feishu').hidden = !result.feishu_url;
}

function renderBatch(next) {
    const section = $('batch');
    section.hidden = !next.batch.length;
    if (!next.batch.length) return;

    const completed = next.batch.filter(item => item.status === 'complete').length;
    const failed = next.batch.filter(item => item.status === 'failed').length;
    const summary = `${completed} / ${next.batch.length} ${t('batchFiles')}`
        + (failed ? ` · ${failed} ${t('batchFailed')}` : '');
    if ($('batch-summary').textContent !== summary) $('batch-summary').textContent = summary;
    const list = $('batch-items');
    const key = JSON.stringify(next.batch) + language;
    if (list.dataset.key !== key) {
        list.dataset.key = key;
        list.replaceChildren();
        for (const item of next.batch) {
            const row = document.createElement('li');
            const status = {pending: 'batchPending', running: 'working', complete: 'complete', failed: 'batchFailed'};
            row.textContent = `${item.name} · ${t(status[item.status])}`;
            if (item.error) {
                const error = document.createElement('small');
                error.textContent = item.error;
                row.append(error);
            }
            list.append(row);
        }
    }

    const allComplete = completed === next.batch.length;
    section.querySelector('.batch-output').setAttribute('aria-label', t('batchOutput'));
    for (const output of ['separate', 'merge']) {
        const button = $('batch-' + output);
        button.disabled = next.busy || !!next.record.merged;
        button.setAttribute('aria-pressed', String(batchOutput === output));
    }
    if (!next.busy) {
        const readyToMerge = allComplete && batchOutput === 'merge' && !next.record.merged;
        $('start').disabled = allComplete && !readyToMerge;
        $('start').textContent = t(readyToMerge ? 'batchMergeFiles'
            : $('start').disabled ? 'batchDone' : failed ? 'batchRetry' : 'batchStart');
    }
}

for (const output of ['separate', 'merge']) {
    $('batch-' + output).onclick = () => {
        batchOutput = output;
        renderBatch(state);
    };
}

function renderText(){const article=$('transcript'),query=$('search-input').value.trim();article.replaceChildren();if(!query){article.textContent=currentText;$('search-count').textContent='';return;}let start=0,count=0,index;const source=currentText.toLocaleLowerCase(),term=query.toLocaleLowerCase();while((index=source.indexOf(term,start))!==-1){article.append(document.createTextNode(currentText.slice(start,index)));const mark=document.createElement('mark');mark.textContent=currentText.slice(index,index+query.length);article.append(mark);start=index+query.length;count++;}article.append(document.createTextNode(currentText.slice(start)));$('search-count').textContent=count+' '+t('matches');}
async function refresh(){if(loading)return;loading=true;try{render(await call('get_state'));}catch(e){toast(errorText(e));}finally{loading=false;}}
async function choose(kind='media'){try{const next=await call('choose_file',kind);if(next){render(next,true);setPage('workspace');}}catch(e){toast(errorText(e));}}
async function copy(text){try{if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(text);else{const el=document.createElement('textarea');el.value=text;el.style.position='fixed';el.style.left='-9999px';document.body.append(el);el.select();const ok=document.execCommand('copy');el.remove();if(!ok)throw new Error();}toast(t('copied'));}catch(e){toast(t('copyFailed'));}}
for (const [id, kind] of [
    ['import', 'media'], ['library-import', 'media'], ['empty-import', 'media'],
    ['import-video', 'video'], ['import-audio', 'audio'],
]) $(id).onclick = () => choose(kind);
$('nav-import').onclick=()=>setPage('home');$('brand').onclick=event=>{event.preventDefault();setPage('home');};$('nav-history').onclick=$('view-all').onclick=$('back-library').onclick=()=>setPage('library');
$('library-query').oninput=$('library-filter').onchange=()=>{if(state)renderHistory(state.history);};
function renderKeyStatus(settings) {
    const availability = t(settings.api_ready ? 'keySet' : 'keyMissing');
    const storage = t(settings.keychain_supported ? 'keychainHelp' : 'keySession');
    $('key-status').textContent = [availability, storage, settings.keychain_error].filter(Boolean).join(' ');
}
function renderGrokKeyStatus(settings) {
    $('grok-key-status').textContent = t(settings.grok_webhook_configured ? 'grokKeySet' : 'grokKeyMissing');
}
function renderAgentSettings() {
    $('grok-bridge').hidden = $('default-agent').value !== 'grok';
}
$('default-agent').onchange = renderAgentSettings;
$('nav-settings').onclick=async()=>{try{const values=await call('get_settings'),form=$('settings-form');for(const key of ['ffmpeg','url','mode','local_model','agent','asr_prompt','ai_prompt','grok_path','grok_webhook_url'])form.elements[key].value=values[key]||'';form.elements.key.value='';form.elements.grok_webhook_key.value='';renderAgentSettings();renderKeyStatus(values);renderGrokKeyStatus(values);$('settings-message').textContent='';setPage('settings');}catch(e){toast(errorText(e));}};
$('language').onchange=async event=>{try{await call('set_language',event.target.value);applyLanguage(event.target.value);if(state){state.language=language;render(state);renderKeyStatus(state);$('settings-message').textContent='';}}catch(e){toast(errorText(e));$('language').value=language;}};
$('settings-form').onsubmit=async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;try{const result=await call('save_settings',Object.fromEntries(new FormData(event.target)));event.target.elements.key.value='';event.target.elements.grok_webhook_key.value='';$('settings-message').textContent=t(result.keychain_saved?'keychainSaved':result.session_key?'keySaved':'settingsSaved');await refresh();if(state)renderKeyStatus(state);renderGrokKeyStatus({grok_webhook_configured:result.grok_webhook_configured});}catch(e){$('settings-message').textContent=errorText(e);}finally{button.disabled=false;}};
for(const button of document.querySelectorAll('[data-browse]'))button.onclick=async()=>{try{const path=await call('choose_setting',button.dataset.browse);if(path)$('settings-form').elements[button.dataset.browse].value=path;}catch(e){toast(errorText(e));}};
$('check-environment').onclick=async()=>{const button=$('check-environment');button.disabled=true;$('settings-message').textContent=t('checking');try{await call('check_environment');$('settings-message').textContent=t('environmentReady');}catch(e){$('settings-message').textContent=errorText(e);}finally{button.disabled=false;}};
$('start').onclick=async()=>{if(!state?.source||state.busy)return;const mode=state.mode||'api';const force=!state.batch.length&&state.record.status==='complete';if(force&&mode==='api'&&!window.confirm(t('confirmApi')))return;if(mode==='api'&&!state.api_ready&&(!state.batch.length||state.batch.some(item=>item.status!=='complete'))){toast(t('requireKey'));$('nav-settings').click();return;}if(mode==='local'&&!state.local_ready){toast(t('requireLocal'));$('nav-settings').click();return;}try{await call('start',mode,force,batchOutput);await refresh();}catch(e){toast(errorText(e));}};
$('copy').onclick = () => copy(currentText);
$('handoff').onclick = async () => {
    $('handoff').disabled = true;
    try {
        await call('start_agent', state.job_id);
        await refresh();
    } catch (error) {
        toast(errorText(error));
        renderAgent(state);
    }
};
for (const kind of ['markdown', 'feishu']) {
    $('ai-' + kind).onclick = async () => {
        try {
            await call('open_agent_result', kind, state.job_id);
        } catch (error) {
            toast(errorText(error));
        }
    };
}
for(const extension of ['txt','md'])$('export-'+extension).onclick=async()=>{try{const result=await call('export_text',extension);document.querySelector('.export-menu').open=false;if(result)toast(t('exported')+result.path);}catch(e){toast(errorText(e));}};
$('preview').onclick=async()=>{try{await call('open_item','original');}catch(e){toast(errorText(e));}};$('open-folder').onclick=async()=>{try{await call('open_item','folder');}catch(e){toast(errorText(e));}};
$('search-toggle').onclick=()=>{$('search-bar').hidden=!$('search-bar').hidden;if(!$('search-bar').hidden)$('search-input').focus();};$('search-close').onclick=()=>{$('search-bar').hidden=true;$('search-input').value='';renderText();};$('search-input').oninput=renderText;$('search-bar').onsubmit=event=>{event.preventDefault();$('transcript').querySelector('mark')?.scrollIntoView({block:'center'});};document.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key==='f'&&page==='workspace'){event.preventDefault();$('search-bar').hidden=false;$('search-input').focus();}if(event.key==='Escape'){$('search-close').click();document.querySelector('.export-menu').open=false;}});
document.addEventListener('dragover',event=>event.preventDefault());document.addEventListener('drop',event=>event.preventDefault());
applyLanguage('en');setPage('home');window.addEventListener('pywebviewready',()=>{refresh();setInterval(refresh,1400);});
