/* Audarr card for Home Assistant — https://github.com/apristel/ha-audarr (by apristel, GPL-3.0)
   Library at a glance, live downloads with covers, CD rips, recently added, upcoming releases and quick actions.
   Data comes from the Audarr integration over HA's websocket; covers through HA's own login (no API key in the browser). */
const CARD_VERSION = '0.1.8';
const LISTS = {           // pop-up lists: the card's own tiles and chips, and dashboard tiles (tap_action fire-dom-event, audarr: <kind>)
  missing: { t: 'Missing albums', open: '#/wanted/missing' }, cutoff: { t: 'Upgrades wanted', open: '#/wanted/cutoff' },
  mismatch: { t: 'Wrong files', open: '#/wanted/mismatch' }, queue: { t: 'Downloads', open: '#/activity/queue' },
  health: { t: 'Health', open: '#/system/status' }, recent: { t: 'Recently added', open: '#/activity/history' },
  upcoming: { t: 'Coming up', open: '#/calendar' } };
const SECTIONS = ['header', 'stats', 'buddies', 'downloads', 'ripping', 'recent', 'upcoming', 'wanted', 'artists', 'actions'];
const OFF_BY_DEFAULT = ['wanted', 'artists'];          // a big grid: opt-in (or its own card)

class AudarrCard extends HTMLElement {
  static getStubConfig() { return { type: 'custom:audarr-card' }; }

  static getConfigForm() {
    return {
      schema: [
        { name: 'title', selector: { text: {} } },
        { name: 'entry_id', selector: { config_entry: { integration: 'audarr' } } },
        { type: 'grid', name: '', schema: SECTIONS.map(s => ({ name: 'show_' + s, selector: { boolean: {} } })) },
        { name: 'recent_count', selector: { number: { min: 3, max: 12, mode: 'box' } } },
        { name: 'wanted_count', selector: { number: { min: 6, max: 120, mode: 'box' } } },
      ],
      computeLabel: s => ({ title: 'Title', entry_id: 'Audarr', recent_count: 'Recently added (how many)',
        show_stats: 'Library numbers', show_buddies: 'Buddies (avatars and status)', show_downloads: 'Downloads', show_ripping: 'CD ripping', show_recent: 'Recently added',
        show_upcoming: 'Upcoming releases', show_actions: 'Action buttons', show_header: 'Header',
        show_wanted: 'Wanted albums (covers)', show_artists: 'All artists (grid)', wanted_count: 'Wanted albums shown at first' }[s.name] || s.name),
    };
  }

  setConfig(config) {
    const changed=this._config?.entry_id!==config?.entry_id;
    if(changed){this._clearCovers();this._data=null;this._artists=null;this._closeAlbum();this._buddyPicks=new Map();this._loadRequest=(this._loadRequest||0)+1;}
    this._config = Object.assign({ recent_count: 8, wanted_count: 24 }, config || {});
    SECTIONS.forEach(s => { if (this._config['show_' + s] === undefined) this._config['show_' + s] = !OFF_BY_DEFAULT.includes(s); });
    this._wantedLimit = this._config.wanted_count;
    this._searching = this._searching || new Set();
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
    this._render();
    if(changed&&this._hass)this._load();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._start();
  }

  getCardSize() { return 8; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: 'auto' }; }

  connectedCallback() {
    if (this._hass && !this._timer) this._start();
    if (!this._onAction) {
      this._onAction = e => {          // one card answers even when a dashboard has several
        const a = e.detail && e.detail.audarr;
        if (!a || AudarrCard._lastAction === e || !this.isConnected) return;
        AudarrCard._lastAction = e;
        this._openFromAction(typeof a === 'string' ? a : a.open);
      };
      window.addEventListener('ll-custom', this._onAction);
    }
  }

  _openFromAction(k) {
    if (k === 'browse') this._browse();
    else if(k==='buddies')this._push({view:'buddies'});
    else if (k === 'add') this._push({ view: 'add' });
    else if (LISTS[k]) this._push({ view: 'list', kind: k });
  }
  disconnectedCallback() {
    this._loadRequest=(this._loadRequest||0)+1;
    clearInterval(this._timer); this._timer = null;
    if (this._onAction) { window.removeEventListener('ll-custom', this._onAction); this._onAction = null; }
    if (this._onKey) window.removeEventListener('keydown', this._onKey);
    this._main = null; this._pop = null;
    (this._unsubs || []).forEach(u => { try { u(); } catch (e) { /* gone */ } });
    this._unsubs = [];
    if(this._io){this._io.disconnect();this._io=null;}
    this._clearCovers();
  }

  async _start() {
    if (this._timer) return;
    await this._load();
    if(!this.isConnected)return;
    this._timer = setInterval(() => this._load(), 15000);
    this._unsubs = [];
    for (const ev of ['audarr_grab', 'audarr_import', 'audarr_failure', 'audarr_rip']) {
      try { this._unsubs.push(await this._hass.connection.subscribeEvents(() => setTimeout(() => this._load(), 800), ev)); }
      catch (e) { /* not allowed for this user: polling still works */ }
    }
  }

  async _load() {
    const sequence=this._loadRequest=(this._loadRequest||0)+1;
    try {
      const msg = { type: 'audarr/summary' };
      if (this._config.entry_id) msg.entry_id = this._config.entry_id;
      const data=await this._hass.connection.sendMessagePromise(msg);
      if(sequence!==this._loadRequest)return;
      this._data = data;
      if (this._config.show_wanted&&!data.features?.library_only) {
        this._wanted = await this._hass.connection.sendMessagePromise(Object.assign({ type: 'audarr/wanted', limit: this._wantedLimit },
          this._config.entry_id ? { entry_id: this._config.entry_id } : {}));
      }
      if (this._config.show_artists && (!this._artists || Date.now() - this._artistsAt > 60000)) await this._loadArtists();
      this._err = null;
      const top = this._pop && this._pop[this._pop.length - 1];
      if(top&&['buddies','buddycatalog','buddyartist','buddyalbum'].includes(top.view)) {if(top.view==='buddies')top.data=(this._data.buddies||{}).connections||[];this._renderPop();}
      if (top && top.view === 'list' && ['queue', 'health', 'recent', 'upcoming'].includes(top.kind)) { top.data = this._listFromSummary(top.kind); this._renderPop(); }
    } catch (e) {
      this._err = e && e.message ? e.message : 'Audarr is not reachable';
    }
    this._render();
  }

  _ws(type, extra) {
    return this._hass.connection.sendMessagePromise(Object.assign({ type }, extra || {}, this._config.entry_id ? { entry_id: this._config.entry_id } : {}));
  }

  async _loadArtists() {
    this._artists = (await this._ws('audarr/artists')).artists || [];
    this._artistsAt = Date.now();
  }

  /* covers: fetched with HA's auth, kept as blob URLs */
  _buddyName(bid){return (this._data?.buddies?.connections||[]).find(b=>b.id===+bid)?.name||'Your buddy';}
  _buddyState(b){return b.status==='active'?(b.online?'Connected':'Offline · reconnecting'):({pending:'Needs approval',waiting:'Waiting for approval',inviting:'Invitation ready'}[b.status]||b.status);}
  _buddyAvatar(b){return `<span class="cv buddy-face round" ${b.avatar_hash?this._cvAttr('buddy-avatar',b.id+'/'+b.avatar_hash):''}><span class="ini">${this._esc((b.name||'?').slice(0,1))}</span></span>`;}
  _buddyTile(b,esc){return `<button class="buddy-person" data-buddy-catalog="${b.id}" ${b.status!=='active'?'disabled':''}>${this._buddyAvatar(b)}<span class="info"><b>${esc(b.name)}</b><small><i class="buddy-dot ${b.status==='active'&&b.online?'online':''}"></i>${esc(this._buddyState(b))}</small></span><span aria-hidden="true">›</span></button>`;}
  async _buddyCatalog(v){
    const peers=(this._data?.buddies?.connections||[]).filter(b=>b.status==='active'&&(!v.bid||b.id===v.bid));
    v.pages=v.pages||{};v.records=v.records||{};
    const more=v.moreBid;v.moreBid=null;
    const data=await Promise.all(peers.map(async b=>{
      const cached=v.records[b.id];
      if(more&&b.id!==more&&cached)return cached;
      if(!b.online)return {bid:b.id,name:b.name,records:[],total:0,error:'Offline; reconnecting automatically.'};
      try{const page=v.pages[b.id]||1,result=await this._ws('audarr/buddy_browse',{view:'catalog',buddy_id:b.id,page,search:v.q||''});
        const records=(page>1&&cached?cached.records:[]).concat(result.records||[]);
        return {bid:b.id,name:b.name,records:[...new Map(records.map(a=>[a.id,a])).values()],total:result.total,page};
      }catch(error){return {bid:b.id,name:b.name,records:cached?.records||[],total:cached?.total||0,page:cached?.page||0,error:error.message||'Could not open this library.'};}
    }));
    return {sources:data};
  }
  _buddyHtml(v,esc){
    const d=v.data,peers=this._data?.buddies?.connections||[];
    const cover=(kind,id,bid)=>`<div class="cv ${kind==='artist'?'round':'big'}" ${this._cvAttr('buddy-'+kind,bid+'/'+id)}></div>`;
    const picks=this._buddyPicks||(this._buddyPicks=new Map());
    const buddyName=this._buddyName(v.bid);
    const copy=(kind,count,label)=>`<button class="primary" data-buddy-review="${kind}" ${!count?'disabled':''}>${esc(label)}</button>`;
    if(v.view==='buddies')return {main:peers.map(b=>this._buddyTile(b,esc)).join('')||'<div class="msg">No buddies connected yet.</div>',foot:'<div class="acts"><button data-buddy-all>Browse all libraries</button><button data-buddy-activity>Copy activity</button></div>'};
    if(v.view==='buddycatalog'){
      for(const source of d.sources||[])v.records[source.bid]=source;
      const rows=(d.sources||[]).flatMap(s=>s.records.map(a=>({...a,bid:s.bid,source:s.name}))).sort((a,b)=>String(a.name).localeCompare(String(b.name)));
      return {main:`<div class="buddy-tools"><label>Library<select id="buddy-source"><option value="0">All buddies</option>${peers.filter(b=>b.status==='active').map(b=>`<option value="${b.id}" ${v.bid===b.id?'selected':''}>${esc(b.name)}${b.online?'':' · Offline'}</option>`).join('')}</select></label><label>Search shared artists<input id="buddy-find" type="search" value="${esc(v.q||'')}" placeholder="All artists shown by default"></label><button data-buddy-find>Search</button><button data-buddy-refresh>Refresh</button></div><div class="buddy-selection"><span data-buddy-count>${picks.size} selected</span><button data-buddy-select>Choose visible</button><button data-buddy-clear>Clear</button></div>`+
        (d.sources||[]).filter(s=>s.error).map(s=>`<p class="msg err">${esc(s.name)}: ${esc(s.error)} <button data-buddy-retry="${s.bid}">Retry</button></p>`).join('')+
        `<div class="agrid buddy-agrid">${rows.map(a=>`<div class="buddy-pick"><label><input type="checkbox" aria-label="Select ${esc(a.name)} from ${esc(a.source)}" data-buddy-pick="${a.bid}/${a.id}" ${picks.has(a.bid+'/'+a.id)?'checked':''}> Select artist</label><button class="art" data-buddy-artist="${a.id}" data-bid="${a.bid}">${cover('artist',a.id,a.bid)}<span class="n">${esc(a.name)}</span><span class="s">${esc(a.source)}</span></button></div>`).join('')}</div>`+(rows.length?'':'<div class="msg">No shared artists found. Clear your search or check that a buddy is online and sharing music.</div>')+
        (d.sources||[]).filter(s=>s.records.length<s.total).map(s=>`<button class="more" data-buddy-more="${s.bid}">More from ${esc(s.name)} · ${s.records.length} of ${s.total}</button>`).join(''),
        foot:`<div class="acts">${copy('artists',picks.size,'Review selected artists…')}<button data-buddy-activity>Copy activity</button></div>`};
    }
    if(v.view==='buddyartist')return {main:`<div class="ph-head">${cover('artist',d.id,v.bid)}<div><div class="pt">${esc(d.name)}</div><p class="s">Shared by ${esc(buddyName)}</p><p>${esc([d.country,d.disambiguation].filter(Boolean).join(' · '))}</p></div></div><div class="wgrid">${(d.albums||[]).map(a=>`<button class="alb" data-buddy-album="${a.id}" data-bid="${v.bid}">${cover('album',a.id,v.bid)}<span class="n">${esc(a.title)}</span><span class="s">${esc((a.release_date||'').slice(0,4))} · ${a.track_count||0} tracks</span></button>`).join('')}</div>`,foot:`<div class="acts">${copy('artist',1,'Copy artist…')}<button data-buddy-activity>Copy activity</button></div>`};
    if(v.view==='buddyalbum'){
      const eligible=(d.tracks||[]).filter(t=>t.available&&!t.owned&&!t.edition_mismatch);
      if(!v.selectedTracks)v.selectedTracks=new Set(eligible.map(t=>t.id));
      const duration=seconds=>Math.floor((seconds||0)/60)+':'+String(Math.round(seconds||0)%60).padStart(2,'0');
      return {main:`<div class="ph-head">${cover('album',d.id,v.bid)}<div><div class="pt">${esc(d.title)}</div><p>${esc(d.artist_name)} · ${esc((d.release_date||'').slice(0,4))}</p><p class="s">Shared by ${esc(buddyName)}</p></div></div><div class="buddy-selection"><span data-track-count>${v.selectedTracks.size} songs selected</span><button data-track-all>Select available</button><button data-track-none>Clear</button></div><div class="buddy-tracks">${(d.tracks||[]).map(t=>`<label><input type="checkbox" data-buddy-track="${t.id}" ${!t.available||t.owned||t.edition_mismatch?'disabled':v.selectedTracks.has(t.id)?'checked':''}><span>${esc(t.number)}</span><b>${esc(t.title)}</b><small>${t.owned?'Already in your library':t.edition_mismatch?'Different edition':t.available?esc(t.quality||'Available'):'Not shared'}</small><span>${duration(t.duration)}</span></label>`).join('')}</div>`+(d.tracks?.some(t=>t.edition_mismatch)?'<p class="msg">Some tracks belong to a different album edition and cannot be copied safely. Those tracks are excluded.</p>':''),foot:`<div class="acts">${copy('tracks',v.selectedTracks.size,'Review selected songs…')}${copy('album',eligible.length,'Copy available album…')}<button data-buddy-activity>Copy activity</button></div>`};
    }
    if(v.view==='buddycopy'){
      const opt=(rows,key)=>rows.map(row=>`<option value="${row.id}" ${row.id===(v.copySettings?.[key]??d.defaults?.[key])?'selected':''}>${esc(row.name||row.path)}</option>`).join('');
      return {main:`<h3>${esc(v.label)}</h3><p>Copy into your Audarr library. Existing owned songs are skipped. This starts only when you choose Start copy.</p><ul>${(v.artists||[]).map(a=>`<li>${esc(a.name)} · ${esc(a.source)}</li>`).join('')}</ul><div class="form"><label>Root folder<select data-copy-setting="root_folder_id">${opt(d.roots||[],'root_folder_id')}</select></label><label>Quality profile<select data-copy-setting="quality_profile_id">${opt(d.quality_profiles||[],'quality_profile_id')}</select></label><label>Metadata profile<select data-copy-setting="metadata_profile_id">${opt(d.metadata_profiles||[],'metadata_profile_id')}</select></label></div>${!d.roots?.length?'<p class="msg err">No root folder is configured. Add a library folder before copying.</p>':''}${v.copyError?'<p class="msg err">'+esc(v.copyError)+'</p>':''}`,foot:`<div class="acts"><button data-back>Back</button><button class="primary" data-buddy-start ${v.copying||!d.roots?.length?'disabled':''}>${v.copying?'Starting…':'Start copy'}</button></div>`};
    }
    if(v.view==='buddyactivity'){
      const report=v.reportData;
      let main=report?`<div class="buddy-report"><h3>Artist copy selection</h3><p>${esc(report.message||report.state)}</p>${(report.artists||[]).map(a=>`<div><b>${esc(a.name||'Artist')}</b> · ${esc(a.source||'')}<p>${a.queued||0} albums queued · ${a.owned||0} owned · ${a.already_queued||0} already queued</p>${(a.errors||[]).map(e=>`<p class="err">${esc(e.album||'')}: ${esc(e.message)}</p>`).join('')}</div>`).join('')}</div>`:'';
      main+=`<h3>Buddy copies</h3>`+(d.transfers||[]).map(t=>{const progress=t.status==='completed'?100:t.total?Math.max(0,Math.min(100,100*t.done/t.total)):0;return `<article class="buddy-transfer"><b>${esc(t.title||'Music copy')}</b><p>${esc(this._buddyName(t.buddy_id))} · ${esc(t.status)} · ${Math.round(progress)}%</p><div class="bar"><i style="width:${progress}%"></i></div><p class="s">${esc(t.message||'')}</p>${['waiting','blocked','failed'].includes(t.status)?`<button data-transfer-retry="${t.id}">Retry / resume</button>`:''}${['queued','downloading','waiting','blocked'].includes(t.status)?`<button data-transfer-cancel="${t.id}">Cancel copy</button>`:''}${v.confirmCancel===t.id?`<div class="buddy-confirm"><p>Cancel this copy? Already imported music stays in your library.</p><button data-transfer-confirm="${t.id}">Yes, cancel copy</button><button data-transfer-keep>Keep copying</button></div>`:''}</article>`;}).join('');
      if(!d.transfers?.length)main+='<p class="msg">No buddy transfers yet. New copies will appear here automatically.</p>';
      return {main,foot:'<div class="acts"><button data-buddy-refresh>Refresh now</button></div>'};
    }
    return {main:''};
  }
  _bindBuddies(root,v){
    root.querySelectorAll('[data-buddy-catalog]').forEach(b=>b.onclick=()=>this._push({view:'buddycatalog',bid:+b.dataset.buddyCatalog}));
    root.querySelectorAll('[data-buddy-all]').forEach(b=>b.onclick=()=>this._push({view:'buddycatalog',bid:0}));
    root.querySelectorAll('[data-buddy-activity]').forEach(b=>b.onclick=()=>this._push({view:'buddyactivity'}));
    if(!v)return;
    root.querySelectorAll('[data-buddy-artist]').forEach(b=>b.onclick=()=>this._push({view:'buddyartist',bid:+b.dataset.bid,id:+b.dataset.buddyArtist}));
    root.querySelectorAll('[data-buddy-album]').forEach(b=>b.onclick=()=>this._push({view:'buddyalbum',bid:+b.dataset.bid,id:+b.dataset.buddyAlbum}));
    root.querySelectorAll('[data-buddy-refresh]').forEach(b=>b.onclick=()=>{v.err=null;this._fetchView(v);});
    if(v.err||!v.data)return;
    if(v.view==='buddycatalog'){
      const picks=this._buddyPicks||(this._buddyPicks=new Map()),rows=(v.data?.sources||[]).flatMap(s=>s.records.map(a=>({...a,bid:s.bid,source:s.name})));
      const count=()=>{const n=root.querySelector('[data-buddy-count]');if(n)n.textContent=picks.size+' selected';root.querySelectorAll('[data-buddy-review="artists"]').forEach(b=>b.disabled=!picks.size);};
      const add=a=>{if(picks.size>=100&&!picks.has(a.bid+'/'+a.id)){this._toast('Choose up to 100 artists at a time.');return false;}picks.set(a.bid+'/'+a.id,{buddy_id:a.bid,artist_id:a.id,name:a.name,source:a.source});return true;};
      root.querySelectorAll('[data-buddy-pick]').forEach(input=>input.onchange=()=>{if(input.checked){const a=rows.find(a=>a.bid+'/'+a.id===input.dataset.buddyPick);if(a&&!add(a))input.checked=false;}else picks.delete(input.dataset.buddyPick);count();});
      const select=root.querySelector('[data-buddy-select]');if(select)select.onclick=()=>{rows.forEach(add);this._renderPop();};
      const clear=root.querySelector('[data-buddy-clear]');if(clear)clear.onclick=()=>{picks.clear();this._renderPop();};
      const source=root.querySelector('#buddy-source');if(source)source.onchange=()=>this._push({view:'buddycatalog',bid:+source.value,q:v.q||''});
      const search=()=>this._push({view:'buddycatalog',bid:v.bid,q:root.querySelector('#buddy-find').value.trim().slice(0,200)});
      const find=root.querySelector('[data-buddy-find]');if(find)find.onclick=search;
      const input=root.querySelector('#buddy-find');if(input)input.onkeydown=e=>{if(e.key==='Enter')search();};
      root.querySelectorAll('[data-buddy-more]').forEach(b=>b.onclick=()=>{const id=+b.dataset.buddyMore;v.pages[id]=(v.records[id]?.page||0)+1;v.moreBid=id;this._fetchView(v);});
      root.querySelectorAll('[data-buddy-retry]').forEach(b=>b.onclick=()=>{v.moreBid=+b.dataset.buddyRetry;this._fetchView(v);});
    }
    if(v.view==='buddyalbum'){
      const count=()=>{root.querySelector('[data-track-count]').textContent=v.selectedTracks.size+' songs selected';root.querySelectorAll('[data-buddy-review="tracks"]').forEach(b=>b.disabled=!v.selectedTracks.size);};
      root.querySelectorAll('[data-buddy-track]').forEach(input=>input.onchange=()=>{if(input.checked)v.selectedTracks.add(+input.dataset.buddyTrack);else v.selectedTracks.delete(+input.dataset.buddyTrack);count();});
      root.querySelector('[data-track-all]').onclick=()=>{v.selectedTracks=new Set(v.data.tracks.filter(t=>t.available&&!t.owned&&!t.edition_mismatch).map(t=>t.id));this._renderPop();};
      root.querySelector('[data-track-none]').onclick=()=>{v.selectedTracks.clear();this._renderPop();};
    }
    root.querySelectorAll('[data-buddy-review]').forEach(b=>b.onclick=()=>{
      const mode=b.dataset.buddyReview;
      if(mode==='artists'||mode==='artist'){const artists=mode==='artist'?[{buddy_id:v.bid,artist_id:v.id,name:v.data.name,source:this._buddyName(v.bid)}]:[...(this._buddyPicks||new Map()).values()];if(artists.length)this._push({view:'buddycopy',mode:'artists',artists,label:'Copy '+artists.length+' artist'+(artists.length===1?'':'s')});}
      else {const tracks=mode==='album'?v.data.tracks.filter(t=>t.available&&!t.owned&&!t.edition_mismatch).map(t=>t.id):[...v.selectedTracks];if(tracks.length)this._push({view:'buddycopy',mode:'tracks',bid:v.bid,album:v.id,tracks,label:v.data.title+' · '+tracks.length+(tracks.length===1?' song from ':' songs from ')+this._buddyName(v.bid)});}
    });
    const start=root.querySelector('[data-buddy-start]');if(start)start.onclick=async()=>{
      if(v.copying)return;const settings={};root.querySelectorAll('[data-copy-setting]').forEach(input=>settings[input.dataset.copySetting]=+input.value);
      v.copySettings=settings;
      if(Object.values(settings).some(id=>!id)){v.copyError='Choose a folder and both profiles.';this._renderPop();return;}
      v.copying=true;start.disabled=true;start.textContent='Starting…';
      try{const result=await this._ws(v.mode==='artists'?'audarr/buddy_copy_artists':'audarr/buddy_copy_tracks',{...settings,...(v.mode==='artists'?{artists:v.artists.map(a=>({buddy_id:a.buddy_id,artist_id:a.artist_id}))}:{buddy_id:v.bid,album_id:v.album,track_ids:v.tracks})});
        if(v.mode==='artists')this._buddyPicks?.clear();this._toast('Copy queued');if(this._pop?.includes(v)){this._pop=this._pop.filter(x=>x!==v);this._push({view:'buddyactivity',report:result.report_id});}
      }catch(error){v.copying=false;v.copyError=error.message||'Could not start the copy.';if(this._pop?.includes(v))this._renderPop();}
    };
    root.querySelectorAll('[data-transfer-retry]').forEach(b=>b.onclick=()=>this._buddyTransfer(v,+b.dataset.transferRetry,'retry'));
    root.querySelectorAll('[data-transfer-cancel]').forEach(b=>b.onclick=()=>{v.confirmCancel=+b.dataset.transferCancel;this._renderPop();});
    root.querySelectorAll('[data-transfer-confirm]').forEach(b=>b.onclick=()=>this._buddyTransfer(v,+b.dataset.transferConfirm,'cancel'));
    const keep=root.querySelector('[data-transfer-keep]');if(keep)keep.onclick=()=>{v.confirmCancel=null;this._renderPop();};
  }
  async _buddyTransfer(v,id,action){try{await this._ws('audarr/buddy_transfer_action',{transfer_id:id,action});v.confirmCancel=null;await this._fetchView(v);}catch(error){this._toast(error.message||'Could not update the copy.');}}
  _clearCovers(){Object.values(this._covers||{}).forEach(url=>{if(url)URL.revokeObjectURL(url);});this._covers={};}
  _cover(kind, id) {
    if (!id || !this._data) return '';
    this._covers = this._covers || {};
    const key = kind + id;
    if (this._covers[key] !== undefined) return this._covers[key] || '';
    this._covers[key] = null;
    const cache=this._covers,entry=this._data.entry_id;
    const parts=String(id).split('/');
    const path=kind==='buddy-avatar'?`/api/audarr/${entry}/buddy/${parts[0]}/avatar?v=${encodeURIComponent(parts[1]||'')}`:kind.startsWith('buddy-')?`/api/audarr/${entry}/buddy/${parts[0]}/cover/${kind.slice(6)}/${parts[1]}`:kind==='lookup'?`/api/audarr/${entry}/lookupcover?name=${id}`:`/api/audarr/${entry}/cover/${kind}/${id}`;
    this._hass.fetchWithAuth(path)
      .then(r => r.ok ? r.blob() : null)
      .then(b => {
        if(this._covers!==cache)return;
        const url = this._covers[key] = b ? URL.createObjectURL(b) : '';
        if (url && this._popEl) this._popEl.querySelectorAll(`[data-cv="${key}"]`).forEach(e => { e.style.backgroundImage = `url(${url})`; e.classList.add('has'); });
        if (!this._rr) this._rr = requestAnimationFrame(() => { this._rr = 0; this._render(); });
      })
      .catch(() => { if(this._covers===cache)this._covers[key] = ''; });
    return '';
  }

  _open(hash) {
    if (this._data && this._data.url) window.open(this._data.url + '/' + (hash || ''), '_blank', 'noopener');
  }

  async _action(cmd, label) {
    try {
      await this._hass.callService('audarr', 'run_command', Object.assign({ command: cmd }, this._config.entry_id ? { config_entry_id: this._config.entry_id } : {}));
      this._toast(label + ' started');
    } catch (e) { this._toast('Audarr: ' + (e.message || e)); }
  }

  async _searchAlbum(id, label) {
    try {
      await this._hass.callService('audarr', 'search_album', Object.assign({ album_id: [Number(id)] }, this._config.entry_id ? { config_entry_id: this._config.entry_id } : {}));
      this._searching.add(String(id)); this._toast('Searching for ' + label); this._render();
    } catch (e) { this._toast('Audarr: ' + (e.message || e)); }
  }

  /* ---- library browser pop-up: a small stack of views (artists › artist › album) with Back ---- */
  _esc(x) { return String(x == null ? '' : x).replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m])); }

  _cvAttr(kind, id) {
    const key = kind + id, url = this._covers && this._covers[key];
    return `data-cv="${key}" data-ck="${kind}" data-cid="${id}"` + (url ? ` style="background-image:url(${url})"` : '');
  }

  _artistTile(a, esc) {
    const n = a.albums_with_files || 0, t = a.album_count || 0;
    return `<div class="art" data-artist="${a.id}" data-name="${esc((a.name || '') + ' ' + (a.sort_name || '')).toLowerCase()}">
        <div class="cv round" ${this._cvAttr('artist', a.id)}><span class="ini">${esc((a.name || '?').replace(/^the\s+/i, '').slice(0, 1))}</span></div>
        <div class="n">${esc(a.name)}</div><div class="s">${n}/${t} album${t === 1 ? '' : 's'}</div></div>`;
  }

  _filterTiles(root, q) {
    q = (q || '').trim().toLowerCase();
    let shown = 0;
    root.querySelectorAll('[data-name]').forEach(e => { const ok = !q || e.dataset.name.includes(q); e.style.display = ok ? '' : 'none'; shown += ok; });
    const none = root.querySelector('.none'); if (none) none.hidden = shown > 0;
    this._lazyCovers(root);
  }

  /* only fetch art for tiles that scroll into view (big libraries) */
  _lazyCovers(root) {
    if (!this._io) this._io = new IntersectionObserver(es => es.forEach(e => {
      if (!e.isIntersecting) return;
      this._io.unobserve(e.target);
      const url = this._cover(e.target.dataset.ck, e.target.dataset.cid);
      if (url) { e.target.style.backgroundImage = `url(${url})`; e.target.classList.add('has'); }
    }), { rootMargin: '300px' });
    root.querySelectorAll('[data-ck]').forEach(e => {
      if (this._covers && this._covers[e.dataset.cv]) e.classList.add('has');
      else if (e.offsetParent !== null) this._io.observe(e);
    });
  }

  _browse() { this._push({ view: 'artists' }); }
  _openArtist(id) { if (Number(id)) this._push({ view: 'artist', id: Number(id) }); }
  _openAlbum(id) { if (Number(id)) this._push({ view: 'album', id: Number(id) }); }

  _push(v) {
    const body = this._popEl && this._popEl.querySelector('.body');
    if (this._pop && body) this._pop[this._pop.length - 1].scroll = body.scrollTop;
    const prev = this._pop && this._pop[this._pop.length - 2];   // artist › album › same artist: just go back
    if (prev && ['artist','album'].includes(v.view) && prev.view === v.view && prev.id === v.id && prev.bid === v.bid) return this._back();
    this._pop = (this._pop || []).concat([v]);
    this._renderPop();
    this._fetchView(v);
  }

  _back() {
    if (!this._pop || this._pop.length < 2) return this._closeAlbum();
    this._pop = this._pop.slice(0, -1);
    const top = this._pop[this._pop.length - 1];
    if (top.view === 'artists' && !this._artists) { top.data = null; this._fetchView(top); }
    this._renderPop();
  }

  async _fetchView(v) {
    if(v.loading)return;
    v.loading=true;v.err=null;clearTimeout(v.pollTimer);
    try {
      if(v.view==='buddies')v.data=(this._data?.buddies||{}).connections||[];
      else if(v.view==='buddycatalog')v.data=await this._buddyCatalog(v);
      else if(v.view==='buddyartist'||v.view==='buddyalbum')v.data=await this._ws('audarr/buddy_browse',{view:v.view==='buddyartist'?'artist':'album',buddy_id:v.bid,item_id:v.id});
      else if(v.view==='buddycopy')v.data=await this._ws('audarr/add_options');
      else if(v.view==='buddyactivity'){
        v.data=await this._ws('audarr/buddy_activity');
        if(v.report)try{v.reportData=await this._ws('audarr/buddy_copy_report',{report_id:v.report});}catch(error){v.reportData={state:'Could not read the selection report: '+(error.message||'try again')};}
      }
      else if (v.view === 'artists') { await this._loadArtists(); v.data = this._artists; }
      else if (v.view === 'add') v.data = v.data || {};
      else if (v.view === 'list') {
        if (['missing', 'cutoff', 'mismatch'].includes(v.kind)) {
          v.limit = v.limit || 50;
          v.data = await this._ws('audarr/wanted', { kind: v.kind, limit: v.limit });
        } else {
          if (!this._data) await this._load();
          v.data = this._listFromSummary(v.kind);
        }
      }
      else if (v.view === 'addform') v.data = await this._ws('audarr/add_options');
      else if (v.view === 'artist') {
        v.data = await this._ws('audarr/artist', { artist_id: v.id });
        // a just-added artist: Audarr fetches the discography in the background, so look again a few times
        if (v.fresh && !(v.data.albums || []).length && (v.tries = (v.tries || 0) + 1) < 8)
          setTimeout(() => { if (this._pop && this._pop.includes(v)) this._fetchView(v); }, 2500);
      }
      else v.data = await this._ws('audarr/album', { album_id: v.id });
    } catch (e) { v.err = (e && e.message) || 'Audarr did not answer'; }
    v.loading=false;
    if (this._pop && this._pop[this._pop.length - 1] === v) this._renderPop();
    if(v.view==='buddyactivity'&&this._pop?.includes(v))v.pollTimer=setTimeout(()=>{if(this.isConnected&&this._pop?.[this._pop.length-1]===v)this._fetchView(v);},v.err?5000:2000);
  }

  _listFromSummary(kind) {
    const d = this._data || {};
    if (kind === 'queue') return { rows: d.queue || [] };
    if (kind === 'health') return { rows: d.health || [] };
    if (kind === 'recent') return { rows: d.recent || [] };
    return { rows: d.upcoming || [] };
  }

  _listHtml(v, esc) {
    const d = v.data, k = v.kind, cv = id => `<div class="cv ls" ${this._cvAttr('album', id)}></div>`;
    const yr = x => (x || '').slice(0, 4);
    const srch = (x) => `<button class="srch sm ${this._searching.has(String(x.id)) ? 'on' : ''}" title="Search for it now" data-lsearch="${x.id}" data-label="${esc(x.title)}">${this._searching.has(String(x.id)) ? '…' : '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>'}</button>`;
    const row = (id, title, sub, right, extra) => `<div class="lrow" ${id ? `data-album="${id}"` : ''}>${cv(id)}<div class="info"><div class="n">${esc(title)}</div><div class="s">${sub}</div>${extra || ''}</div>${right || ''}</div>`;
    const empty = { missing: 'Nothing missing: every monitored album is in the library.', cutoff: 'No upgrades wanted: everything meets its quality profile.',
      mismatch: 'No wrong files.', queue: 'Nothing downloading right now.', health: 'All good: no health issues.', recent: 'Nothing added yet.', upcoming: 'No releases coming up.' }[k];
    if (['missing', 'cutoff', 'mismatch'].includes(k)) {
      const al = d.albums || [];
      if (!al.length) return `<div class="msg">${empty}</div>`;
      return `<div class="lcount">${Number(d.total || al.length).toLocaleString()} album${d.total === 1 ? '' : 's'}</div>` + al.map(x => {
        const sub = [esc(x.artist_name), yr(x.release_date), esc(x.album_type && x.album_type !== 'Album' ? x.album_type : '')].filter(Boolean).join(' · ');
        const extra = k === 'cutoff' ? `<div class="s q">${esc(x.quality_title || 'unknown')} → wants ${esc(x.wanted_profile || 'better')}</div>`
          : k === 'mismatch' ? `<div class="s q">files don't match the tracklist${x.track_count ? ` (${x.tracks_have || 0}/${x.track_count} tracks)` : ''}</div>`
          : x.last_search ? `<div class="s">last searched ${new Date(x.last_search * 1000).toLocaleDateString()}</div>` : '';
        return row(x.id, x.title, sub, k === 'mismatch' ? '' : srch(x), extra);
      }).join('') + (d.total > al.length ? `<button class="more" data-lmore="1">Show more (${(d.total - al.length).toLocaleString()} left)</button>` : '');
    }
    const rows = (d && d.rows) || [];
    if (!rows.length) return `<div class="msg">${empty}</div>`;
    if (k === 'health') return rows.map(h => `<div class="hrow ${esc(h.type)}"><span class="dot"></span><div class="info"><div class="n wrap">${esc(h.message)}</div><div class="s">${esc(h.source || '')}${h.type ? ' · ' + esc(h.type) : ''}</div></div></div>`).join('');
    if (k === 'queue') return rows.map(x => {
      const p = Math.max(0, Math.min(100, x.progress || (x.status === 'importing' ? 100 : 0)));
      const st = x.status === 'downloading' ? `${x.progress != null ? Math.round(x.progress) + '%' : 'downloading'}${x.eta ? ' · ' + esc(x.eta) : ''}` : esc(x.status);
      return row(x.album_id, x.album_title, `${esc(x.artist_name)} · ${st}${x.quality_title ? ' · ' + esc(x.quality_title) : ''}`, '',
        `${['downloading', 'queued', 'importing'].includes(x.status) ? `<div class="bar"><i style="width:${Math.max(2, p)}%"></i></div>` : ''}` +
        `${x.status_message ? `<div class="s q wrap">${esc(x.status_message)}</div>` : ''}<div class="s rel">${esc(x.title || '')}</div>`);
    }).join('');
    if (k === 'recent') return rows.map(x => row(x.album_id, x.album, `${esc(x.artist)}${x.year ? ' · ' + esc(x.year) : ''} · ${x.event === 'ripped' ? 'CD rip' : 'imported'} ${x.date ? new Date(x.date * 1000).toLocaleDateString() : ''}${x.quality ? ' · ' + esc(String(x.quality).toUpperCase()) : ''}`)).join('');
    return rows.map(x => row(x.id, x.title, `${esc(x.artist_name)} · ${esc(x.album_type || 'Album')} · ${new Date(x.release_date + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}`)).join('');
  }

  _lookupLine(a) {
    return [a.disambiguation, a.type, a.country, a.begin ? 'since ' + String(a.begin).slice(0, 4) : ''].filter(Boolean).join(' · ');
  }

  _addLast() { try { return JSON.parse(localStorage.getItem('audarr-card-add') || '{}'); } catch (e) { return {}; } }

  async _lookup(v) {
    const term = (v.q || '').trim();
    if (term.length < 2) { v.results = null; v.lerr = null; return this._renderResults(v); }
    v.busy = term; this._renderResults(v);
    try {
      const r = await this._ws('audarr/lookup', { term });
      if (v.busy !== term) return;                       // a newer search is on its way
      v.results = r.artists || []; v.lerr = null;
    } catch (e) { if (v.busy !== term) return; v.lerr = (e && e.message) || 'Search failed'; }
    v.busy = null;
    this._renderResults(v);
  }

  _renderResults(v) {
    const box = this._popEl && this._popEl.querySelector('.results');
    if (!box || this._pop[this._pop.length - 1] !== v) return;
    const esc = s => this._esc(s);
    let h;
    if (v.lerr) h = `<div class="msg err">${esc(v.lerr)}</div>`;
    else if (v.busy && !v.results) h = '<div class="msg">Searching MusicBrainz…</div>';
    else if (!v.results) h = '<div class="msg">Type an artist or band name. Results come from MusicBrainz; pick the right one by its description and country.</div>';
    else if (!v.results.length) h = `<div class="msg">Nothing found for “${esc(v.q)}”.</div>`;
    else {
      // photos are found by name, so only the best match of each name gets one (not every same-named band)
      const seen = new Set();
      h = (v.busy ? '<div class="msg sm">Searching…</div>' : '') + v.results.map((a, i) => {
        const k = (a.name || '').toLowerCase(), photo = !seen.has(k); seen.add(k);
        return `
        <div class="res"><div class="cv rs round" ${photo ? this._cvAttr('lookup', encodeURIComponent(a.name)) : ''}><span class="ini">${esc((a.name || '?').slice(0, 1))}</span></div>
          <div class="info"><div class="n">${esc(a.name)}</div><div class="s">${esc(this._lookupLine(a)) || '&nbsp;'}</div></div>
          ${a.in_library ? `<button class="mini" data-artist="${a.in_library}">In library ›</button>` : `<button class="mini primary" data-addpick="${i}">＋ Add</button>`}</div>`; }).join('');
    }
    box.innerHTML = h;
    box.querySelectorAll('[data-artist]').forEach(b => b.addEventListener('click', () => this._openArtist(b.dataset.artist)));
    box.querySelectorAll('[data-addpick]').forEach(b => b.addEventListener('click', () => {
      const a = v.results[+b.dataset.addpick], k = (a.name || '').toLowerCase();
      this._push({ view: 'addform', a, photo: v.results.findIndex(x => (x.name || '').toLowerCase() === k) === +b.dataset.addpick });
    }));
    this._lazyCovers(box);
  }

  async _doAdd(v) {
    const f = {};
    this._popEl.querySelectorAll('[data-f]').forEach(e => { f[e.dataset.f] = e.type === 'checkbox' ? e.checked : e.value; });
    ['root_folder_id', 'quality_profile_id', 'metadata_profile_id'].forEach(k => { f[k] = Number(f[k]); });
    try { localStorage.setItem('audarr-card-add', JSON.stringify(f)); } catch (e) { /* private mode */ }
    v.adding = true; v.formErr = null; this._renderPop();
    try {
      const r = await this._ws('audarr/add_artist', Object.assign({ mbid: v.a.mbid }, f));
      this._toast(`Added ${r.name || v.a.name}, fetching the discography`);
      this._artists = null;
      this._pop = this._pop.filter(x => x.view !== 'add' && x.view !== 'addform');
      if (!this._pop.length) this._pop = null;
      this._push({ view: 'artist', id: r.artist_id, fresh: true });
    } catch (e) {
      v.adding = false; v.formErr = (e && e.message) || 'Audarr could not add the artist';
      if (this._pop && this._pop[this._pop.length - 1] === v) this._renderPop();
    }
  }

  _closeAlbum() { this._pop = null; if (this._popEl) { this._popEl.hidden = true; this._popEl.innerHTML = ''; } }

  _renderPop() {
    const el = this._popEl, P = this._pop;
    if (!el || !P || !P.length) return;
    const v = P[P.length - 1], esc = s => this._esc(s), d = v.data;
    const dur = sec => { const t = Math.round(sec || 0); return t ? Math.floor(t / 60) + ':' + String(t % 60).padStart(2, '0') : ''; };
    const size = n => { n = Number(n || 0); const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; while (n >= 1000 && i < 4) { n /= 1000; i++; } return (i < 3 ? n.toFixed(0) : n.toFixed(1)) + ' ' + u[i]; };
    const crumb = v.view === 'list' ? (LISTS[v.kind] || {}).t : { buddies:'Buddies',buddycatalog:'Buddy libraries',buddyartist:'Shared artist',buddyalbum:'Shared album',buddycopy:'Review your copy',buddyactivity:'Buddy copy activity',artists: 'Artists', artist: 'Artist', album: 'Album', add: 'Add artist', addform: 'Add artist' }[v.view];
    const pv = P[P.length - 2];
    let top = `<div class="pbar">${pv ? `<button class="back" data-back="1">‹ ${esc({buddies:'Buddies',buddycatalog:'Buddy libraries',buddyartist:(pv.data||{}).name||'Shared artist',buddyalbum:'Shared album',buddycopy:'Review copy',buddyactivity:'Copy activity',artists: 'Artists', artist: (pv.data || {}).name || 'Artist', album: 'Album', add: 'Search', addform: 'Add artist', list: (LISTS[pv.kind] || {}).t }[pv.view])}</button>` : `<span class="crumb">${crumb}</span>`}`;
    let main = '', foot = '';
    if (v.err) main = `<div class="msg err">${esc(v.err)}</div>`+(['buddycatalog','buddyartist','buddyalbum','buddyactivity','buddycopy'].includes(v.view)?'<button data-buddy-refresh>Try again</button>':'');
    else if (!d) main = '<div class="msg">Loading…</div>';
    else if (['buddies','buddycatalog','buddyartist','buddyalbum','buddycopy','buddyactivity'].includes(v.view)) {
      const shared=this._buddyHtml(v,esc);main=shared.main;foot=shared.foot||'';
    } else if (v.view === 'list') {
      top = top.replace(`<span class="crumb">${crumb}</span>`, `<span class="crumb">${esc(LISTS[v.kind].t)}</span>`);
      main = this._listHtml(v, esc);
      foot = `<div class="acts">${v.kind === 'missing' && (d.albums || []).length ? '<button data-lcmd="missing_album_search" data-label="Search all missing">Search all missing</button>' : ''}
          <button class="primary" data-popen="${LISTS[v.kind].open}">Open in Audarr</button></div>`;
    } else if (v.view === 'add') {
      top += `<input class="pfind" type="search" placeholder="Search for an artist to add…" value="${esc(v.q || '')}" enterkeyhint="search">`;
      main = '<div class="results"></div>';
    } else if (v.view === 'addform') {
      const a = v.a, o = d, last = Object.assign({}, o.defaults || {}, this._addLast());
      const opt = (xs, sel) => xs.map(x => `<option value="${esc(x[0])}" ${String(x[0]) === String(sel) ? 'selected' : ''}>${esc(x[1])}</option>`).join('');
      const pick = (xs, want) => (xs.find(x => String(x.id) === String(want)) || xs[0] || {}).id;
      main = `<div class="ph-head"><div class="cv pc round" ${v.photo ? this._cvAttr('lookup', encodeURIComponent(a.name)) : ''}><span class="ini">${esc((a.name || '?').slice(0, 1))}</span></div>
          <div class="pi"><div class="pt">${esc(a.name)}</div><div class="pm">${esc(this._lookupLine(a))}</div></div></div>` +
        (!o.roots.length ? '<div class="msg err">Add a root folder in Audarr first (Settings › Media Management).</div>' : `
        <div class="form">
          <label>Root folder<select data-f="root_folder_id">${opt(o.roots.map(r => [r.id, r.path]), pick(o.roots, last.root_folder_id))}</select></label>
          <label>Monitor<select data-f="monitor">${opt([['all', 'All albums'], ['future', 'Future albums only'], ['missing', 'Missing albums'], ['existing', 'Existing albums'], ['first', 'First album'], ['latest', 'Latest album'], ['none', 'None']], last.monitor || 'all')}</select>
            <small>Which of the artist's albums Audarr should look for.</small></label>
          <label>Monitor new albums<select data-f="monitor_new">${opt([['all', 'All new albums'], ['none', 'None']], last.monitor_new || 'all')}</select></label>
          <label>Quality profile<select data-f="quality_profile_id">${opt(o.quality_profiles.map(p => [p.id, p.name]), pick(o.quality_profiles, last.quality_profile_id))}</select></label>
          <label>Metadata profile<select data-f="metadata_profile_id">${opt(o.metadata_profiles.map(p => [p.id, p.name]), pick(o.metadata_profiles, last.metadata_profile_id))}</select>
            <small>Which release types count as albums (studio, EPs, live…).</small></label>
          <label class="chk"><input type="checkbox" data-f="search" ${last.search === false ? '' : 'checked'}> Start searching for missing albums</label>
          ${v.formErr ? `<div class="msg err">${esc(v.formErr)}</div>` : ''}
        </div>`);
      foot = o.roots.length ? `<div class="acts"><button data-back="1">Cancel</button><button class="primary" data-doadd="1" ${v.adding ? 'disabled' : ''}>${v.adding ? 'Adding…' : 'Add ' + esc(a.name)}</button></div>` : '';
    } else if (v.view === 'artists') {
      top += `<input class="pfilter" type="search" placeholder="Find an artist…" value="${esc(v.q || '')}">${!this._data?.features?.library_only?'<button class="addb" data-addview="1" title="Add an artist">＋ Add</button>':''}`;
      main = `<div class="agrid">${d.map(a => this._artistTile(a, esc)).join('')}</div><div class="msg none" hidden>No artist matches.</div>`;
    } else if (v.view === 'artist') {
      const al = (d.albums || []).slice().sort((a, b) => String(b.release_date || '').localeCompare(String(a.release_date || '')));
      const group = a => (a.secondary_types || []).length ? 'Live, compilations & more' : a.album_type === 'EP' ? 'EPs' : a.album_type === 'Single' ? 'Singles' : a.album_type === 'Album' || !a.album_type ? 'Albums' : 'Other';
      const order = ['Albums', 'EPs', 'Singles', 'Live, compilations & more', 'Other'];
      const tile = a => {
        const t = a.track_count || 0, h = a.tracks_have || 0, y = (a.release_date || '').slice(0, 4);
        const badge = t && h >= t ? '<span class="bd ok">✓</span>' : h ? `<span class="bd part">${h}/${t}</span>` : a.downloading ? '<span class="bd dl">↓</span>' : a.monitored ? '<span class="bd miss">missing</span>' : '';
        return `<div class="alb ${!a.monitored && !h ? 'off' : ''}" data-album="${a.id}" title="${esc(a.title)}"><div class="cv big" ${this._cvAttr('album', a.id)}><span class="ini">${esc((a.title || '?').slice(0, 1))}</span>${badge}</div>
          <div class="n">${esc(a.title)}</div><div class="s">${y || '—'}${a.quality_title && h ? ' · ' + esc(a.quality_title) : ''}</div></div>`;
      };
      main = `<div class="ph-head"><div class="cv pc round" ${this._cvAttr('artist', d.id)}><span class="ini">${esc((d.name || '?').slice(0, 1))}</span></div>
          <div class="pi"><div class="pt">${esc(d.name)}</div>
            <div class="pm">${[d.artist_type, d.country].filter(Boolean).map(esc).join(' · ')}</div>
            <div class="pm"><span class="chip ${d.albums_with_files >= d.album_count && d.album_count ? 'ok' : d.albums_with_files ? 'warn' : 'bad'}">${d.albums_with_files}/${d.album_count} albums</span>
              <span class="sz">${(d.track_file_count || 0).toLocaleString()} tracks · ${size(d.size_on_disk)}</span></div></div></div>
        ${d.overview ? `<div class="ov" data-ov="1">${esc(d.overview)}</div>` : ''}` +
        order.map(g => { const xs = al.filter(a => group(a) === g); return xs.length ? `<div class="disc">${g} · ${xs.length}</div><div class="wgrid">${xs.map(tile).join('')}</div>` : ''; }).join('') +
        (al.length ? '' : `<div class="msg">${v.fresh && (v.tries || 0) < 8 ? 'Fetching the discography from MusicBrainz…' : 'No albums for this artist yet.'}</div>`);
      foot = `<div class="acts"><button class="primary" data-popen="#/artist/${d.id}">Open in Audarr</button></div>`;
    } else {
      const a = d, tr = a.tracks || [], discs = [...new Set(tr.map(t => t.medium || 1))], total = tr.reduce((n, t) => n + (t.duration || 0), 0);
      const have = tr.filter(t => t.have).length, y = (a.release_date || '').slice(0, 4), searching = this._searching.has(String(a.id));
      const list = discs.map(m => (discs.length > 1 ? `<div class="disc">Disc ${m}</div>` : '') + tr.filter(t => (t.medium || 1) === m).map(t => `
          <div class="trk ${t.have ? '' : 'miss'}"><span class="no">${esc(t.number)}</span><span class="tt">${esc(t.title)}</span>
            <span class="q">${t.have ? esc(t.quality || '') : 'missing'}</span><span class="d">${dur(t.duration)}</span>
            <span class="ok">${t.have ? '✓' : ''}</span></div>`).join('')).join('');
      main = `<div class="ph-head"><div class="cv pc" ${this._cvAttr('album', a.id)}></div>
          <div class="pi"><div class="pt">${esc(a.title)}</div><div class="pa" data-artist="${a.artist_id}" title="All albums by ${esc(a.artist_name)}">${esc(a.artist_name)} ›</div>
            <div class="pm">${[y, a.album_type || 'Album', tr.length ? tr.length + ' tracks' : '', total ? Math.round(total / 60) + ' min' : ''].filter(Boolean).map(esc).join(' · ')}</div>
            <div class="pm">${have === tr.length && tr.length ? `<span class="chip ok">In library${a.quality_title ? ' · ' + esc(a.quality_title) : ''}</span>`
              : `<span class="chip ${have ? 'warn' : 'bad'}">${have}/${tr.length} tracks</span>`}
              ${a.downloading ? '<span class="chip blue">downloading</span>' : ''}${a.size_on_disk ? ` <span class="sz">${size(a.size_on_disk)}</span>` : ''}</div></div></div>
        <div class="trks">${list || '<div class="msg">No track list yet.</div>'}</div>`;
      foot = `<div class="acts">${have < tr.length || !tr.length ? `<button data-psearch="1">${searching ? 'Searching…' : 'Search now'}</button>` : ''}
          <button class="primary" data-popen="#/artist/${a.artist_id}">Open in Audarr</button></div>`;
    }
    top += `<button class="x" title="Close" data-close="1">✕</button></div>`;
    const oldBody = el.querySelector('.body'), keep = this._shown === v && oldBody ? oldBody.scrollTop : null;
    el.innerHTML = `<div class="sheet v-${v.view}" role="dialog" aria-modal="true">${top}<div class="body">${main}</div>${foot}</div>`;
    this._shown = v;
    el.hidden = false;
    const body = el.querySelector('.body'), q = s => el.querySelector(s);
    el.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', () => this._closeAlbum()));
    el.querySelectorAll('[data-back]').forEach(b => b.addEventListener('click', () => this._back()));
    el.querySelectorAll('[data-artist]').forEach(b => b.addEventListener('click', () => this._openArtist(b.dataset.artist)));
    el.querySelectorAll('[data-album]').forEach(b => b.addEventListener('click', () => this._openAlbum(b.dataset.album)));
    el.querySelectorAll('[data-ov]').forEach(b => b.addEventListener('click', () => b.classList.toggle('open')));
    if (q('[data-popen]')) q('[data-popen]').addEventListener('click', e => this._open(e.currentTarget.dataset.popen));
    if (q('[data-psearch]')) q('[data-psearch]').addEventListener('click', async () => { await this._searchAlbum(d.id, d.title); this._renderPop(); });
    el.querySelectorAll('[data-lsearch]').forEach(b => b.addEventListener('click', async e => { e.stopPropagation(); await this._searchAlbum(b.dataset.lsearch, b.dataset.label); this._renderPop(); }));
    el.querySelectorAll('[data-lmore]').forEach(b => b.addEventListener('click', () => { v.limit = Math.min(500, (v.limit || 50) + 100); this._fetchView(v); }));
    el.querySelectorAll('[data-lcmd]').forEach(b => b.addEventListener('click', () => this._action(b.dataset.lcmd, b.dataset.label)));
    el.querySelectorAll('[data-addview]').forEach(b => b.addEventListener('click', () => this._push({ view: 'add' })));
    this._bindBuddies(el,v);
    if (q('[data-doadd]')) q('[data-doadd]').addEventListener('click', () => this._doAdd(v));
    const fi = q('.pfind');
    if (fi) {
      fi.addEventListener('input', () => { v.q = fi.value; clearTimeout(this._lt); this._lt = setTimeout(() => this._lookup(v), 450); });
      fi.addEventListener('keydown', e => { if (e.key === 'Enter') { clearTimeout(this._lt); this._lookup(v); } });
      this._renderResults(v);
      if (!v.q) fi.focus();
    }
    const f = q('.pfilter');
    if (f) {
      f.addEventListener('input', () => { v.q = f.value; body.scrollTop = 0; this._filterTiles(body, f.value); });
      if (v.q) this._filterTiles(body, v.q);
      if (!v.scroll && window.matchMedia('(hover: hover)').matches) f.focus();
    }
    body.scrollTop = keep != null ? keep : (v.scroll || 0);
    this._lazyCovers(body);
  }

  _toast(message) {
    this.dispatchEvent(new CustomEvent('hass-notification', { detail: { message }, bubbles: true, composed: true }));
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;
    const c = this._config, d = this._data, esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    // decimal units, like Home Assistant's own data-size sensors (so the card and the sensor show the same number)
    const size = n => { n = Number(n || 0); const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; while (n >= 1000 && i < 4) { n /= 1000; i++; } return (i < 3 ? n.toFixed(0) : n.toFixed(1)) + ' ' + u[i]; };
    const num = n => Number(n || 0).toLocaleString();
    let body = '';
    if (this._err) body = `<div class="msg err">${esc(this._err)}</div>`;
    else if (!d) body = '<div class="msg">Loading…</div>';
    else {
      const L = d.library || {}, health = d.health || [];
      if (c.show_header) body += `<div class="head">
          <div class="brand"><svg viewBox="0 0 64 64"><circle cx="32" cy="32" r="30" fill="#19b37a"/><circle cx="32" cy="32" r="19" fill="none" stroke="#0b5e41" stroke-width="3"/><path d="M20 46 32 14l12 32" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/><circle cx="32" cy="34" r="3.5" fill="#0b5e41"/></svg>
            <div><div class="t">${esc(c.title || d.instance || 'Audarr')}</div><div class="v">v${esc(d.version)}</div></div></div>
          <div class="chips">${d.healthy ? '<span class="chip ok">● All good</span>' : `<span class="chip warn" data-list="health" title="${esc(health.map(h => h.message).join('\n'))}">● ${health.length} issue${health.length === 1 ? '' : 's'}</span>`}
            ${L.blocked ? `<span class="chip bad" data-list="queue">${L.blocked} blocked</span>` : ''}
            ${d.downloading ? `<span class="chip blue" data-list="queue">${d.downloading} downloading</span>` : ''}</div></div>`;
      if (c.show_stats) body += `<div class="stats">
          <div data-browse="1" title="Browse the library"><b>${num(L.artists)}</b><span>artists</span></div><div data-browse="1" title="Browse the library"><b>${num(L.albums)}</b><span>albums</span></div>
          <div><b>${num(L.files)}</b><span>tracks</span></div><div><b>${size(L.size)}</b><span>on disk</span></div>
          <div class="${L.missing ? 'hl' : ''}" data-list="missing" title="Missing albums"><b>${num(L.missing)}</b><span>missing</span></div></div>`;
      if(c.show_buddies&&d.buddies?.enabled)body+=`<div class="sec"><div class="h hrow"><span>Buddies · ${(d.buddies.connections||[]).filter(b=>b.status==='active'&&b.online).length} connected</span><button data-buddy-all>Browse libraries</button></div><div class="buddy-list">${(d.buddies.connections||[]).map(b=>this._buddyTile(b,esc)).join('')||'<div class="msg">Connect your first buddy in Audarr.</div>'}</div></div>`;
      const q = (d.queue || []).filter(x => ['queued', 'downloading', 'importing', 'completed'].includes(x.status));
      if (c.show_downloads && q.length) body += `<div class="sec"><div class="h">Downloading</div>` + q.slice(0, 6).map(x => `
          <div class="dl" data-album="${x.album_id}"><div class="cv" style="${this._cover('album', x.album_id) ? `background-image:url(${this._cover('album', x.album_id)})` : ''}"></div>
            <div class="info"><div class="n">${esc(x.artist_name)} – ${esc(x.album_title)}</div>
              <div class="bar"><i style="width:${Math.max(2, Math.min(100, x.progress || (x.status === 'importing' ? 100 : 0)))}%"></i></div>
              <div class="s">${esc(x.status === 'downloading' ? (x.progress != null ? Math.round(x.progress) + '%' : 'downloading') + (x.eta ? ' · ' + esc(x.eta) : '') : x.status)} · ${esc(x.quality_title || '')}</div></div></div>`).join('') + '</div>';
      const st = ((d.ripping || {}).stations || []), busy = st.find(s => s.job && ['queued', 'ripping', 'rereading', 'finalizing'].includes(s.job.state));
      if (c.show_ripping && d.features?.rip!==false && busy) {
        const p = busy.progress || 0, r = 26, circ = 2 * Math.PI * r;
        body += `<div class="sec"><div class="h">Ripping a CD</div><div class="rip" data-open="#/rip">
            <svg viewBox="0 0 64 64" class="ring"><circle cx="32" cy="32" r="${r}" class="bg"/><circle cx="32" cy="32" r="${r}" class="fg" style="stroke-dasharray:${circ};stroke-dashoffset:${circ * (1 - p / 100)}"/><text x="32" y="37">${p}%</text></svg>
            <div class="info"><div class="n">${esc(busy.name)}</div><div class="s">${esc(busy.job.state)}${busy.job.message ? ' — ' + esc(busy.job.message) : ''}</div></div></div></div>`;
      }
      const rec = (d.recent || []).slice(0, c.recent_count || 8);
      if (c.show_recent && rec.length) body += `<div class="sec"><div class="h">Recently added</div><div class="row">` + rec.map(x => `
          <div class="alb" title="${esc(x.artist)} – ${esc(x.album)}" data-album="${x.album_id}"><div class="cv big" style="${this._cover('album', x.album_id) ? `background-image:url(${this._cover('album', x.album_id)})` : ''}">${x.event === 'ripped' ? '<span class="tag">CD</span>' : ''}</div>
            <div class="n">${esc(x.album)}</div><div class="s">${esc(x.artist)}</div></div>`).join('') + '</div></div>';
      const up = (d.upcoming || []).slice(0, 4);
      if (c.show_upcoming && d.features?.calendar!==false && up.length) body += `<div class="sec"><div class="h">Coming up</div>` + up.map(x => {
          const dt = new Date(x.release_date + 'T12:00:00');
          return `<div class="up" data-album="${x.id}"><div class="date"><b>${dt.getDate()}</b><span>${dt.toLocaleString(undefined, { month: 'short' })}</span></div>
            <div class="info"><div class="n">${esc(x.title)}</div><div class="s">${esc(x.artist_name)} · ${esc(x.album_type || 'Album')}</div></div></div>`; }).join('') + '</div>';
      const W = this._wanted;
      if (c.show_wanted && W && !d.features?.library_only) {
        body += `<div class="sec"><div class="h">Wanted${W.total ? ' · ' + num(W.total) : ''}</div>` + (!W.albums.length ? '<div class="msg">Nothing missing — every monitored album is in the library.</div>' :
          `<div class="wgrid">` + W.albums.map(x => {
            const y = (x.release_date || '').slice(0, 4), on = this._searching.has(String(x.id)), img = this._cover('album', x.id);
            return `<div class="alb" title="${esc(x.artist_name)} – ${esc(x.title)}" data-album="${x.id}">
              <div class="cv big" style="${img ? `background-image:url(${img})` : ''}">${img ? '' : `<span class="ph">${esc((x.title || '?').slice(0, 1))}</span>`}
                <button class="srch ${on ? 'on' : ''}" title="Search for it now" data-search="${x.id}" data-label="${esc(x.title)}">${on ? '…' : '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>'}</button>
                ${x.album_type && x.album_type !== 'Album' ? `<span class="tag">${esc(x.album_type)}</span>` : ''}</div>
              <div class="n">${esc(x.title)}</div><div class="s">${esc(x.artist_name)}${y ? ' · ' + y : ''}</div></div>`; }).join('') + '</div>' +
          (W.total > W.albums.length ? `<button class="more" data-more="1">Show more (${num(W.total - W.albums.length)} left)</button>` : '')) + '</div>';
      }
      const AR = this._artists;
      if (c.show_artists && AR) body += `<div class="sec"><div class="h hrow"><span>Artists · ${num(AR.length)}</span>
          <input class="afilter" type="search" placeholder="Filter…" value="${esc(this._afilter || '')}"></div>
          <div class="agrid">${AR.map(a => this._artistTile(a, esc)).join('')}</div></div>`;
      if (c.show_actions) body += `<div class="acts">
          ${!d.features?.library_only?'<button data-cmd="MissingAlbumSearch" data-label="Search all missing">Search missing</button><button data-cmd="RssSync" data-label="RSS sync">RSS sync</button>':''}
          <button data-browse="1">Browse library</button>
          ${!d.features?.library_only?'<button data-addartist="1">Add artist</button>':''}
          <button class="primary" data-open="">Open Audarr</button></div>`;
    }
    if (!this._main) {
      this.shadowRoot.innerHTML = `<style>${AudarrCard.css}</style><ha-card></ha-card><div class="pop" hidden></div>`;
      this._main = this.shadowRoot.querySelector('ha-card'); this._popEl = this.shadowRoot.querySelector('.pop');
      this._popEl.addEventListener('click', e => { if (e.target === this._popEl) this._closeAlbum(); });
      this._onKey = e => { if (e.key === 'Escape' && this._pop) this._back(); };
      window.addEventListener('keydown', this._onKey);
    }
    const f = this._main.querySelector('.afilter'), had = f && this.shadowRoot.activeElement === f, sel = had ? [f.selectionStart, f.selectionEnd] : null;
    this._main.innerHTML = `${body}<div class="sig">Audarr · by apristel</div>`;
    const f2 = this._main.querySelector('.afilter');
    if (f2) {
      f2.addEventListener('input', () => { this._afilter = f2.value; this._filterTiles(this._main, f2.value); });
      this._filterTiles(this._main, this._afilter || '');
      if (had) { f2.focus(); try { f2.setSelectionRange(sel[0], sel[1]); } catch (e) { /* */ } }
    }
    this._main.querySelectorAll('[data-album]').forEach(el => el.addEventListener('click', () => this._openAlbum(el.dataset.album)));
    this._main.querySelectorAll('[data-artist]').forEach(el => el.addEventListener('click', () => this._openArtist(el.dataset.artist)));
    this._main.querySelectorAll('[data-browse]').forEach(el => el.addEventListener('click', () => this._browse()));
    this._bindBuddies(this._main);
    this._lazyCovers(this._main);
    this._main.querySelectorAll('[data-list]').forEach(el => el.addEventListener('click', () => this._push({ view: 'list', kind: el.dataset.list })));
    this._main.querySelectorAll('[data-addartist]').forEach(el => el.addEventListener('click', () => this._push({ view: 'add' })));
    this._main.querySelectorAll('[data-open]').forEach(el => el.addEventListener('click', () => this._open(el.dataset.open)));
    this._main.querySelectorAll('[data-cmd]').forEach(el => el.addEventListener('click', e => { e.stopPropagation(); this._action(el.dataset.cmd, el.dataset.label); }));
    this._main.querySelectorAll('[data-search]').forEach(el => el.addEventListener('click', e => { e.stopPropagation(); this._searchAlbum(el.dataset.search, el.dataset.label); }));
    this._main.querySelectorAll('[data-more]').forEach(el => el.addEventListener('click', () => { this._wantedLimit += this._config.wanted_count; this._load(); }));
  }
}

AudarrCard.css = `
  .buddy-list{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}.buddy-person{display:flex;align-items:center;gap:12px;width:100%;text-align:left;border:1px solid var(--line);border-radius:12px;background:var(--secondary-background-color,#20262d);padding:14px;color:inherit}.buddy-person small{display:flex;gap:6px;align-items:center;color:var(--mut);font-size:11px;margin-top:6px}.buddy-person b{font-size:14px}.buddy-person:disabled{opacity:.6}.cv.buddy-face{width:46px;height:46px;flex:none}.buddy-dot{display:inline-block;width:7px;height:7px;background:#78828c;border-radius:50%}.buddy-dot.online{background:var(--ac)}.buddy-tools{display:flex;gap:10px;align-items:end;flex-wrap:wrap;margin-bottom:20px}.buddy-tools label{display:grid;gap:5px;font-size:11px;flex:1;min-width:150px}.buddy-tools input,.buddy-tools select{box-sizing:border-box;width:100%;font:inherit;color:inherit;background:var(--secondary-background-color,#20262d);border:1px solid var(--line);border-radius:7px;padding:10px}.buddy-tools button,.buddy-selection button,.buddy-transfer button{font:inherit;font-size:12px;border:1px solid var(--line);background:transparent;color:inherit;padding:9px 12px;border-radius:7px;cursor:pointer}.buddy-selection{display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:12px;margin-bottom:20px}.buddy-pick label{display:flex;align-items:center;gap:7px;font-size:10px;color:var(--mut);margin-bottom:10px}.buddy-pick .art{width:100%;padding:0;border:0;color:inherit;background:none;font:inherit}.buddy-pick .n,.buddy-pick .s,.buddy-agrid .art>span,.v-buddyartist .alb>span{display:block}.v-buddyartist .alb{background:none;border:0;color:inherit;padding:0;font:inherit;text-align:left;min-width:0}.v-buddyartist .cv.pc{width:100px;height:100px}.buddy-tracks label{display:grid;grid-template-columns:20px 20px 1fr auto 40px;gap:10px;align-items:center;border-bottom:1px solid var(--line);padding:12px 0;font-size:12px}.buddy-tracks small{font-size:10px;color:var(--mut)}.buddy-tracks label:has(input:disabled){opacity:.6}.buddy-tracks b{font-weight:500}.buddy-transfer{padding:18px 0;border-bottom:1px solid var(--line)}.buddy-transfer p{font-size:12px;color:var(--mut);margin:8px 0}.buddy-transfer button{margin:8px 7px 0 0}.buddy-confirm{padding:12px;border:1px solid #a86453;border-radius:8px;margin-top:10px}.buddy-report{padding:16px;border:1px solid var(--line);border-radius:10px;margin-bottom:20px}.buddy-report p{font-size:12px;line-height:1.7}.buddy-report>div{padding:12px 0;border-top:1px solid var(--line);font-size:12px}.buddy-report h3,.buddy-transfer h3{font-size:17px}.buddy-tools+.msg{padding:10px}.buddy-selection>span{margin-right:auto}.v-buddycopy h3{font-size:20px}.v-buddycopy .body>p{font-size:13px;line-height:1.8;color:var(--mut)}.v-buddycopy li{font-size:12px;margin:8px 0}.v-buddycopy .form{margin-top:22px}@media(max-width:500px){.buddy-tools label{min-width:120px}.buddy-tracks label{grid-template-columns:20px 18px 1fr 35px;gap:6px}.buddy-tracks small{grid-column:3/5;grid-row:auto}.buddy-tracks label>span:last-child{grid-column:4;grid-row:1}.buddy-tracks label{position:relative}.buddy-list{grid-template-columns:1fr}}
  :host { --ac: #19b37a; --ac2: #2be09a; --fg: var(--primary-text-color); --mut: var(--secondary-text-color); --line: var(--divider-color, rgba(127,127,127,.2)); }
  ha-card { padding: 16px; overflow: hidden; }
  .msg { padding: 18px; color: var(--mut); } .msg.err { color: var(--error-color, #e2574c); }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
  .brand { display: flex; align-items: center; gap: 10px; } .brand svg { width: 38px; height: 38px; filter: drop-shadow(0 4px 10px rgba(25,179,122,.4)); }
  .brand .t { font-size: 18px; font-weight: 700; } .brand .v { font-size: 12px; color: var(--mut); }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; }
  .chip { font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 999px; background: rgba(127,127,127,.12); }
  .chip.ok { color: var(--ac); background: rgba(25,179,122,.14); } .chip.warn { color: #e8a53a; background: rgba(232,165,58,.15); }
  .chip.bad { color: #e2574c; background: rgba(226,87,76,.14); cursor: pointer; } .chip.blue { color: #3c8fdc; background: rgba(60,143,220,.14); }
  .stats { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; margin: 14px 0 4px; }
  .stats > div { text-align: center; padding: 10px 4px; border-radius: 12px; background: rgba(127,127,127,.07); }
  .stats b { display: block; font-size: 18px; } .stats span { font-size: 11.5px; color: var(--mut); }
  .stats .hl b { color: #e8a53a; } .stats [data-open] { cursor: pointer; }
  .sec { margin-top: 16px; } .h { font-size: 12px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--mut); margin-bottom: 8px; }
  .cv { width: 44px; height: 44px; border-radius: 8px; flex: none; background: rgba(127,127,127,.15) center/cover no-repeat; position: relative; }
  .cv.big { width: 100%; height: auto; aspect-ratio: 1; border-radius: 10px; box-shadow: 0 6px 18px rgba(0,0,0,.25); }
  .dl, .rip, .up { display: flex; align-items: center; gap: 12px; padding: 6px 0; cursor: pointer; }
  .info { flex: 1; min-width: 0; } .n { font-weight: 600; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .s { font-size: 12px; color: var(--mut); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .bar { height: 6px; border-radius: 3px; background: rgba(127,127,127,.18); overflow: hidden; margin: 5px 0 3px; }
  .bar i { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, var(--ac), var(--ac2)); transition: width .6s; }
  .ring { width: 58px; height: 58px; flex: none; } .ring circle { fill: none; stroke-width: 6; } .ring .bg { stroke: rgba(127,127,127,.18); }
  .ring .fg { stroke: var(--ac); stroke-linecap: round; transform: rotate(-90deg); transform-origin: 32px 32px; transition: stroke-dashoffset .6s; }
  .ring text { font-size: 13px; font-weight: 700; text-anchor: middle; fill: var(--fg); }
  .row { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(96px, 1fr); gap: 10px; overflow-x: auto; padding-bottom: 4px; scrollbar-width: thin; }
  .alb { cursor: pointer; min-width: 0; } .alb .n { font-size: 12.5px; margin-top: 6px; } .alb .s { font-size: 11.5px; }
  .tag { position: absolute; right: 6px; top: 6px; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 6px; background: var(--ac); color: #fff; }
  .date { width: 44px; flex: none; text-align: center; border-radius: 10px; padding: 4px 0; background: rgba(25,179,122,.12); color: var(--ac); }
  .date b { display: block; font-size: 17px; line-height: 1.1; } .date span { font-size: 11px; text-transform: uppercase; }
  .acts { display: flex; gap: 8px; margin-top: 16px; flex-wrap: wrap; }
  .acts button { flex: 1 1 auto; font: inherit; font-size: 13px; font-weight: 600; padding: 9px 12px; border-radius: 10px; cursor: pointer;
    border: 1px solid var(--line); background: transparent; color: var(--fg); }
  .acts button:hover { border-color: var(--ac); } .acts button.primary { background: var(--ac); border-color: var(--ac); color: #fff; }
  .wgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: 12px 10px; }
  .wgrid .cv.big { box-shadow: 0 4px 12px rgba(0,0,0,.22); }
  .ph { position: absolute; inset: 0; display: grid; place-items: center; font-size: 30px; font-weight: 700; color: var(--mut); opacity: .5; }
  .srch { position: absolute; right: 6px; bottom: 6px; width: 32px; height: 32px; border-radius: 50%; border: 0; cursor: pointer; display: grid; place-items: center;
    background: rgba(0,0,0,.55); color: #fff; backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px); font-weight: 700; transition: background .15s, transform .1s; }
  .srch svg { width: 17px; height: 17px; fill: none; stroke: currentColor; stroke-width: 2.4; }
  .srch:hover { background: var(--ac); } .srch:active { transform: scale(.92); } .srch.on { background: var(--ac); }
  .more { margin-top: 12px; width: 100%; font: inherit; font-size: 13px; font-weight: 600; padding: 9px; border-radius: 10px; cursor: pointer;
    border: 1px dashed var(--line); background: transparent; color: var(--mut); }
  .more:hover { color: var(--fg); border-color: var(--ac); }
  .pop { position: fixed; inset: 0; z-index: 9; display: grid; place-items: center; padding: 16px; background: rgba(0,0,0,.55);
    backdrop-filter: blur(3px); -webkit-backdrop-filter: blur(3px); animation: fade .15s; }
  .pop[hidden] { display: none; }
  .sheet { position: relative; box-sizing: border-box; width: min(720px, 100%); height: min(86vh, 820px); display: flex; flex-direction: column; overflow: hidden;
    border-radius: 18px; padding: 18px; background: var(--card-background-color, var(--ha-card-background, #1c1c1c)); color: var(--fg);
    box-shadow: 0 20px 60px rgba(0,0,0,.5); animation: rise .18s ease-out; }
  @keyframes fade { from { opacity: 0; } } @keyframes rise { from { transform: translateY(14px); opacity: 0; } }
  .ph-head { display: flex; gap: 14px; align-items: flex-start; }
  .cv.pc { width: 112px; height: 112px; border-radius: 12px; box-shadow: 0 8px 22px rgba(0,0,0,.35); }
  .pi { flex: 1; min-width: 0; } .pt { font-size: 18px; font-weight: 700; line-height: 1.25; } .pa { color: var(--ac); font-weight: 600; margin: 2px 0 6px; }
  .pm { font-size: 12.5px; color: var(--mut); margin-top: 4px; display: flex; gap: 6px; flex-wrap: wrap; align-items: center; } .sz { color: var(--mut); }
  .x { margin-left: auto; border: 0; background: rgba(127,127,127,.15); color: var(--fg); width: 32px; height: 32px; border-radius: 50%; cursor: pointer; flex: none; font-size: 14px; }
  .x:hover { background: rgba(127,127,127,.3); } .x.solo { position: absolute; right: 14px; top: 14px; }
  .pbar { display: flex; align-items: center; gap: 10px; margin: -4px 0 12px; }
  .pbar .crumb { font-size: 12px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--mut); flex: 1; }
  .back { border: 0; background: rgba(127,127,127,.12); color: var(--fg); font: inherit; font-size: 13px; font-weight: 600; padding: 6px 12px 6px 9px;
    border-radius: 999px; cursor: pointer; max-width: 45%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .back:hover { background: rgba(127,127,127,.25); }
  .pbar .back + .x { margin-left: auto; }
  .pfilter, .afilter { flex: 1; min-width: 0; font: inherit; font-size: 14px; padding: 8px 12px; border-radius: 10px; border: 1px solid var(--line);
    background: rgba(127,127,127,.08); color: var(--fg); outline: none; }
  .pfilter:focus, .afilter:focus { border-color: var(--ac); }
  .afilter { flex: 0 1 200px; padding: 5px 10px; font-size: 13px; text-transform: none; letter-spacing: 0; font-weight: 400; }
  .hrow { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .body { flex: 1; min-height: 0; overflow-y: auto; scrollbar-width: thin; overscroll-behavior: contain; margin: 0 -6px; padding: 0 6px; }
  .agrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 14px 10px; }
  .art { cursor: pointer; min-width: 0; text-align: center; } .art .n { font-size: 12.5px; margin-top: 6px; } .art .s { font-size: 11px; }
  .cv.round { width: 100%; height: auto; aspect-ratio: 1; border-radius: 50%; box-shadow: 0 4px 12px rgba(0,0,0,.25); }
  .art:hover .cv, .alb:hover .cv.big { transform: scale(1.03); } .art .cv, .alb .cv.big { transition: transform .15s; }
  .ini { position: absolute; inset: 0; display: grid; place-items: center; font-size: 28px; font-weight: 700; color: var(--mut); opacity: .5; }
  .cv.has .ini, .cv[style*="background-image"] .ini { display: none; }
  .cv.pc.round { width: 112px; height: 112px; }
  .ov { font-size: 13px; color: var(--mut); line-height: 1.45; margin-top: 12px; cursor: pointer;
    display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
  .ov.open { -webkit-line-clamp: unset; display: block; }
  .bd { position: absolute; left: 6px; bottom: 6px; font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 6px; color: #fff; background: rgba(0,0,0,.6); }
  .bd.ok { background: var(--ac); } .bd.part { background: #c98a22; } .bd.miss { background: rgba(226,87,76,.85); } .bd.dl { background: #3c8fdc; }
  .alb.off { opacity: .45; }
  .lrow { display: flex; align-items: center; gap: 12px; padding: 9px 4px; border-bottom: 1px solid var(--line); cursor: pointer; border-radius: 8px; }
  .lrow:hover { background: rgba(127,127,127,.06); }
  .cv.ls { width: 52px; height: 52px; border-radius: 8px; }
  .lrow .s.q { color: #e8a53a; } .s.wrap, .n.wrap { white-space: normal; } .lrow .s.rel { font-size: 11px; opacity: .7; }
  .lcount { font-size: 12px; color: var(--mut); padding: 0 4px 6px; }
  .srch.sm { position: static; width: 34px; height: 34px; flex: none; background: rgba(127,127,127,.18); color: var(--fg); }
  .srch.sm:hover, .srch.sm.on { background: var(--ac); color: #fff; }
  .hrow { display: flex; gap: 12px; align-items: flex-start; padding: 10px 4px; border-bottom: 1px solid var(--line); }
  .hrow .dot { width: 10px; height: 10px; border-radius: 50%; margin-top: 5px; flex: none; background: #3c8fdc; }
  .hrow.warning .dot { background: #e8a53a; } .hrow.error .dot { background: #e2574c; }
  .chip[data-list] { cursor: pointer; } .stats [data-list] { cursor: pointer; } .stats [data-list]:hover { background: rgba(232,165,58,.12); }
  .addb { flex: none; border: 1px solid var(--ac); background: rgba(25,179,122,.12); color: var(--ac); font: inherit; font-size: 13px; font-weight: 700;
    padding: 7px 12px; border-radius: 10px; cursor: pointer; white-space: nowrap; } .addb:hover { background: var(--ac); color: #fff; }
  .pfind { flex: 1; min-width: 0; font: inherit; font-size: 15px; padding: 9px 12px; border-radius: 10px; border: 1px solid var(--ac);
    background: rgba(127,127,127,.08); color: var(--fg); outline: none; }
  .res { display: flex; align-items: center; gap: 12px; padding: 8px 4px; border-bottom: 1px solid var(--line); }
  .res .s { white-space: normal; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
  .cv.rs { width: 52px; height: 52px; flex: none; border-radius: 50%; } .cv.rs .ini { font-size: 20px; }
  .mini { flex: none; font: inherit; font-size: 12.5px; font-weight: 700; padding: 7px 12px; border-radius: 999px; cursor: pointer;
    border: 1px solid var(--line); background: transparent; color: var(--fg); white-space: nowrap; }
  .mini.primary { background: var(--ac); border-color: var(--ac); color: #fff; } .mini:hover { border-color: var(--ac); }
  .msg.sm { padding: 4px 4px 8px; font-size: 12px; }
  .form { display: grid; grid-template-columns: 1fr 1fr; gap: 14px 16px; margin-top: 18px; }
  .form label { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; font-weight: 600; color: var(--mut); }
  .form select { font: inherit; font-size: 14px; font-weight: 400; padding: 9px 10px; border-radius: 10px; border: 1px solid var(--line);
    background: var(--card-background-color, #1c1c1c); color: var(--fg); min-width: 0; }
  .form select:focus { border-color: var(--ac); outline: none; }
  .form small { font-weight: 400; font-size: 11.5px; }
  .form .chk { flex-direction: row; align-items: center; gap: 10px; grid-column: 1 / -1; font-size: 14px; color: var(--fg); font-weight: 500; cursor: pointer; }
  .form .chk input { width: 18px; height: 18px; accent-color: var(--ac); }
  .form .msg { grid-column: 1 / -1; padding: 6px 0; }
  .acts button[disabled] { opacity: .6; cursor: default; }
  .sheet.v-addform, .sheet.v-list { height: auto; max-height: min(86vh, 820px); } .sheet.v-list .body { flex: 1 1 auto; }
  .pa[data-artist] { cursor: pointer; } .pa[data-artist]:hover { text-decoration: underline; }
  .stats [data-browse] { cursor: pointer; } .stats [data-browse]:hover { background: rgba(25,179,122,.12); }
  .trks { margin-top: 14px; border-top: 1px solid var(--line); padding-top: 6px; }
  .disc { font-size: 11.5px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--mut); padding: 10px 4px 4px; }
  .trk { display: grid; grid-template-columns: 26px 1fr auto 42px 16px; gap: 8px; align-items: center; padding: 7px 4px; border-radius: 8px; font-size: 13.5px; }
  .trk:nth-child(odd) { background: rgba(127,127,127,.05); }
  .trk .no { color: var(--mut); text-align: right; font-variant-numeric: tabular-nums; }
  .trk .tt { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .trk .q { font-size: 11px; color: var(--mut); white-space: nowrap; } .trk .d { color: var(--mut); text-align: right; font-variant-numeric: tabular-nums; font-size: 12.5px; }
  .trk .ok { color: var(--ac); font-weight: 700; } .trk.miss .tt { opacity: .55; } .trk.miss .q { color: #e8a53a; }
  .sheet .acts { margin-top: 12px; }
  .sheet.v-album { height: auto; max-height: min(86vh, 820px); } .sheet.v-album .body { flex: 1 1 auto; }
  @media (max-width: 500px) { .pop { padding: 0; place-items: end stretch; } .sheet { width: 100%; max-height: 88vh; border-radius: 18px 18px 0 0; }
    .cv.pc, .cv.pc.round { width: 84px; height: 84px; } .form { grid-template-columns: 1fr; }
    .pbar:has(.pfilter) .crumb, .pbar:has(.pfind) .crumb { display: none; } .agrid { grid-template-columns: repeat(auto-fill, minmax(84px, 1fr)); } .sheet { height: 88vh; } .trk { grid-template-columns: 22px 1fr 40px 14px; } .trk .q { display: none; } }
  .sig { margin-top: 12px; text-align: right; font-size: 10.5px; color: var(--mut); opacity: .55; }
  .buddy-person>.cv.buddy-face{width:46px;height:46px;min-width:46px;aspect-ratio:1}.buddy-person .info{display:flex;flex-direction:column}.buddy-agrid .art .n{white-space:normal}.v-buddyartist .ph-head>.cv{width:112px;height:112px;flex:none}.v-buddycopy .form select{max-width:100%}.buddy-person>.cv .ini{font-size:23px}
  .buddy-agrid{grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:20px}.buddy-person:focus-visible,.buddy-pick .art:focus-visible,.buddy-tools input:focus-visible{outline:2px solid var(--ac);outline-offset:3px}.v-buddycopy .form label{min-width:0}.v-buddyalbum .ph-head>.cv{width:112px;height:112px;flex:none}.buddy-tracks label>span:last-child{white-space:nowrap}
  .h.hrow>button{font:inherit;font-size:11px;letter-spacing:0;text-transform:none;background:transparent;border:1px solid var(--line);color:var(--fg);padding:7px 11px;border-radius:7px;cursor:pointer}
  @media (max-width: 500px) { .stats { grid-template-columns: repeat(6, 1fr); } .stats > div { grid-column: span 2; } .stats > div:nth-child(n+4) { grid-column: span 3; } }
`;

if (!customElements.get('audarr-card')) customElements.define('audarr-card', AudarrCard);
window.customCards = window.customCards || [];
if (!window.customCards.some(c => c.type === 'audarr-card')) {
  window.customCards.push({ type: 'audarr-card', name: 'Audarr', preview: true, description: 'Your music library: downloads, CD rips, recently added, upcoming releases.',
    documentationURL: 'https://github.com/apristel/ha-audarr' });
}
console.info('%c AUDARR-CARD %c ' + CARD_VERSION + ' · by apristel ', 'color:#fff;background:#19b37a;font-weight:700', 'color:#19b37a');
