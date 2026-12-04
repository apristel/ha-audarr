const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function card(){
 const revoked=[];const ctx=vm.createContext({HTMLElement:class{},customElements:{get(){return true;}},window:{customCards:[],addEventListener(){},removeEventListener(){}},console:{info(){}},URL:{revokeObjectURL:u=>revoked.push(u),createObjectURL:()=> 'blob:new'},setTimeout:()=>1,clearTimeout(){},requestAnimationFrame:()=>1,IntersectionObserver:class{}});
 vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../custom_components/audarr/www/audarr-card.js'),'utf8')+';globalThis.Card=AudarrCard;',ctx);
 const c=new ctx.Card();c._config={};c._data={entry_id:'entry1',buddies:{enabled:true,connections:[{id:1,name:'Home',status:'active',online:true},{id:2,name:'Office',status:'active',online:true}]}};c._renderPop=()=>{};c._render=()=>{};c.isConnected=true;c._covers={};return {c,revoked};
}
test('combined buddy browsing retains source identities and isolates failed buddies',async()=>{
 const {c}=card();c._ws=async(type,args)=>{if(args.buddy_id===2)throw Error('Offline');return {records:[{id:1,name:'Artist'}],total:1};};
 const d=await c._buddyCatalog({bid:0});assert.equal(d.sources.length,2);assert.equal(d.sources[0].records[0].id,1);assert.equal(d.sources[1].error,'Offline');
 c._cvAttr=()=>'';const html=c._buddyHtml({view:'buddycatalog',records:{},data:d},s=>c._esc(s)).main;assert.match(html,/data-buddy-pick="1\/1"/);assert.match(html,/Office: Offline/);
});
test('album selection starts with only available unowned matching tracks',()=>{
 const {c}=card();c._cvAttr=()=>'';const v={view:'buddyalbum',bid:1,data:{id:2,title:'Album',artist_name:'Artist',tracks:[{id:1,title:'Ready',available:true},{id:2,title:'Owned',available:true,owned:true},{id:3,title:'Mismatch',available:true,edition_mismatch:true},{id:4,title:'Missing',available:false}]}};
 const html=c._buddyHtml(v,s=>c._esc(s));assert.deepEqual([...v.selectedTracks],[1]);assert.match(html.main,/Already in your library/);assert.match(html.main,/Different edition/);assert.doesNotMatch(html.foot,/data-popen|window.open/);
});
test('copy requires explicit start and sends the reviewed source IDs and destination only',async()=>{
 const {c}=card(),calls=[],pushed=[];c._ws=async(type,args)=>{calls.push({type,args});return {report_id:'a'.repeat(32)};};c._toast=()=>{};c._push=v=>pushed.push(v);
 const v={view:'buddycopy',mode:'artists',data:{},artists:[{buddy_id:2,artist_id:7,name:'Artist',source:'Office'}]};c._pop=[v];
 const start={};const settings=['root_folder_id','quality_profile_id','metadata_profile_id'].map((key,i)=>({dataset:{copySetting:key},value:String(i+1)}));
 const root={querySelectorAll:s=>s==='[data-copy-setting]'?settings:[],querySelector:s=>s==='[data-buddy-start]'?start:null};
 c._bindBuddies(root,v);assert.equal(calls.length,0);await start.onclick();assert.equal(calls.length,1);assert.equal(calls[0].type,'audarr/buddy_copy_artists');assert.equal(calls[0].args.artists[0].buddy_id,2);assert.equal(calls[0].args.root_folder_id,1);assert.equal(pushed[0].view,'buddyactivity');
});
test('copy errors leave the review open for retry without losing the destination choices',async()=>{
 const {c}=card();c._ws=async()=>{throw Error('Buddy offline');};const v={view:'buddycopy',mode:'tracks',data:{},bid:1,album:7,tracks:[3]};c._pop=[v];
 const start={};const root={querySelectorAll:s=>s==='[data-copy-setting]'?['root_folder_id','quality_profile_id','metadata_profile_id'].map(key=>({dataset:{copySetting:key},value:'1'})):[],querySelector:s=>s==='[data-buddy-start]'?start:null};
 c._bindBuddies(root,v);await start.onclick();assert.equal(v.copyError,'Buddy offline');assert.equal(v.copying,false);assert.equal(c._pop[0],v);
});
test('buddy text is escaped and cover cache is released on disconnect or instance change',()=>{
 const {c,revoked}=card();const html=c._buddyTile({id:1,name:'<img onerror=alert(1)>',status:'active',online:true},s=>c._esc(s));assert.match(html,/&lt;img/);assert.doesNotMatch(html,/<img onerror/);
 c._covers={one:'blob:one',two:'blob:two',none:''};c._clearCovers();assert.deepEqual(revoked,['blob:one','blob:two']);assert.deepEqual(Object.keys(c._covers),[]);
});
