/* 仅导出进度字段。普通消息、姓名、附件名、联系信息及完整URL不离开页面。 */
(async(args={})=>{
  const visible=e=>e && e.getClientRects().length && getComputedStyle(e).visibility==='visible' && getComputedStyle(e).display!=='none';
  if(/(^|\.)zhipin\.com$/.test(location.hostname) && /\/.*(?:login|passport|security|captcha|verify)/i.test(location.pathname))return {error:'platform_restricted'};
  if([...document.querySelectorAll('[class*="captcha"],[id*="captcha"],[class*="geetest"],iframe[src*="verify"],iframe[src*="captcha"]')].some(visible))return {error:'platform_restricted'};
  if([...document.querySelectorAll('[class*="login-dialog"],[class*="login-modal"]')].some(visible))return {error:'platform_restricted'};
  if(location.protocol!=='https:' || location.hostname!=='www.zhipin.com' || location.pathname.replace(/\/$/,'')!=='/web/geek/chat'){
    return {error:args.action==='readiness' && (location.href==='about:blank'||location.hostname==='www.zhipin.com')?'page_loading':'page_changed'};
  }
  const container=document.querySelector('.chat-container');
  if(!visible(container))return {error:args.action==='readiness'?'page_loading':'structure_unrecognized'};
  if(args.action==='readiness')return container.querySelector('.label-list') && container.querySelector('.user-list-content')?{ready:true}:{error:'page_loading'};
  const filters=[...container.querySelectorAll('.label-list > ul > li')];
  const selected=filters.find(e=>e.classList.contains('selected'))?.querySelector('.label-name')?.textContent.trim()||null;
  const rows=[...container.querySelectorAll('.user-list-content > ul > li .friend-content-warp')];
  const resumeSuccess=value=>{
    const text=value.replace(/\s+/g,'');
    return /您的附件简历[\s\S]*已发送给Boss/i.test(text) || /对方已同意[，,]?您的附件简历已发送给对方/.test(text);
  };
  const resumeViewed=value=>/对方已查看了您的附件简历/.test(value.replace(/\s+/g,''));
  const companyOf=row=>row?.querySelector('.name-box > span:not(.name-text)')?.textContent.trim()||null;
  const panel=container.querySelector('.chat-conversation');
  const panelCompany=panel?.querySelector('.base-info > span:not(.base-title)')?.textContent.trim()||null;
  const title=panel?.querySelector('.chat-position-content .position-name')?.textContent.trim()||null;
  // 只允许定位已核验的分类控件及会话行，绝不点击会话正文、简历或面试卡片。
  if(args.action==='target'){
    let element;
    if(args.kind==='menu'){
      const item=[...container.querySelectorAll('.label-list .ui-dropmenu-list li')].find(e=>e.textContent.trim()===args.filter);
      if(visible(item))return {action:'ready'};
      element=container.querySelector('.label-list .ui-dropmenu-label');
    }else if(args.kind==='filter'){
      if(selected===args.filter)return {action:'ready'};
      element=[...container.querySelectorAll('.label-list .ui-dropmenu-list li')].find(e=>e.textContent.trim()===args.filter);
    }else if(args.kind==='row'){
      if(selected!==args.filter)return {error:'page_changed'};
      element=rows[args.index];
      if(!element || companyOf(element)!==args.company)return {error:'page_changed'};
      element.scrollIntoView({block:'center'});
    }
    if(!visible(element))return {error:'controls_unavailable'};
    const r=element.getBoundingClientRect();const x=r.left+r.width/2,y=r.top+r.height/2;
    const hit=document.elementFromPoint(x,y);
    if(!hit || !element.contains(hit) || hit.closest('.user-operation'))return {error:'controls_unavailable'};
    return {action:'click',x,y};
  }
  const expected=Number.isInteger(args.index)?rows[args.index]:null;
  const headerName=panel?.querySelector('.base-info .name-text')?.textContent.trim();
  const nameOf=row=>row?.querySelector('.name-text')?.textContent.trim();
  const sameName=headerName?rows.filter(row=>nameOf(row)===headerName):[];
  const uniqueContact=panelCompany?sameName.filter(row=>companyOf(row)===panelCompany).length===1:sameName.length===1;
  const listCompanyMatches=!!expected && companyOf(expected)===args.company;
  const headerNameMatches=!!headerName && nameOf(expected)===headerName;
  // 部分真实会话顶部不显示公司：仅在当前已加载列表中联系人唯一时，使用列表中的公司。
  // 有顶部公司但不一致时仍拒绝；切换后的旧消息节点替换由Python侧另行核验。
  const panelMatched=listCompanyMatches && headerNameMatches && uniqueContact && (!panelCompany || panelCompany===args.company);
  const signals=[];
  // 已核验的系统提示包含附件文件名；仅在页面内匹配，绝不导出或保存原句。
  const systems=[...panel?.querySelectorAll('.im-list .item-system')||[]];
  if(systems.some(e=>resumeSuccess(e.textContent)))signals.push('resume_sent');
  if(systems.some(e=>resumeViewed(e.textContent)))signals.push('resume_viewed');
  const timeText=node=>{
    const text=node?.textContent.trim()||'';
    return /^[\d\s年月日昨天今前周星期一二三四五六七上下午夜早晚午:：./-]{1,60}$/.test(text)?text:null;
  };
  let groupTime=null,exchangeTime=null,viewTime=null;
  for(const message of panel?.querySelectorAll('.im-list > .message-item')||[]){
    const label=message.querySelector(':scope > .item-time');
    if(label)groupTime=timeText(label);
    if(message.classList.contains('item-system') && resumeSuccess(message.textContent)){
      exchangeTime=groupTime?{text:groupTime,basis:label?'message_label':'preceding_group'}:null;
    }
    if(message.classList.contains('item-system') && resumeViewed(message.textContent)){
      viewTime=groupTime?{text:groupTime,basis:label?'message_label':'preceding_group'}:null;
    }
  }
  if(selected==='有面试')signals.push('interview_record');
  const links=[...panel?.querySelectorAll('.chat-position-content a[href]')||[]].map(e=>{
    try{const u=new URL(e.href,location.href);return u.protocol==='https:' && u.hostname==='www.zhipin.com' && /^\/job_detail\/[^/]+\.html$/.test(u.pathname)?u.origin+u.pathname:null}catch{return null}
  }).filter(Boolean);
  const hash=async value=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))).map(v=>v.toString(16).padStart(2,'0')).join('');
  const rowData=await Promise.all(rows.map(async(row,index)=>{
    const company=companyOf(row),name=nameOf(row);
    return {index,company,sync_key:company&&name?await hash(JSON.stringify([company,name,selected])):null,
      // 仅对平台分类、列表时间、已核验成功提示的布尔标记作摘要，不导出聊天预览。
      sync_revision:await hash(JSON.stringify(['resume-event-times-v4',selected,row.querySelector('.time')?.textContent.trim()||'',resumeSuccess(row.querySelector('.last-msg-text')?.textContent||''),resumeViewed(row.querySelector('.last-msg-text')?.textContent||'')]))};
  }));
  for(const row of rowData)row.cacheable=!!row.sync_key && rowData.filter(other=>other.sync_key===row.sync_key).length===1;
  return {selected,rows:rowData,
    panel_matched:panelMatched,company:panelMatched?(panelCompany||companyOf(expected)):null,job_title:panelMatched?title:null,
    identity_diagnostic:{company_header_present:!!panelCompany,list_company_matches:listCompanyMatches,
      header_name_matches:headerNameMatches,unique_contact:uniqueContact,
      company_header_matches:panelCompany?panelCompany===args.company:null},
    job_url:panelMatched && new Set(links).size===1?links[0]:null,signals:panelMatched?signals:[],
    resume_exchange_time:panelMatched?exchangeTime:null,
    // 聊天“已读”不等于查看简历，只认附件简历的明确系统提示。
    resume_view_time:panelMatched?viewTime:null,
    history_count:panel?.querySelectorAll('.im-list > .message-item').length||0,
    has_messages:!!panel?.querySelector('.im-list > .message-item'),
    // 不能将“本次没读到系统提示”当成未交换或删除历史记录。
    scope:'loaded_conversations_only'};
})
