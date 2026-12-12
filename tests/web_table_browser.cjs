const login=require('./web_login.cjs');
const assert=require('node:assert/strict');
const {createRequire}=require('node:module');
const path=require('node:path');
const req=process.env.PUI_BROWSER_MODULES?createRequire(path.join(process.env.PUI_BROWSER_MODULES,'package.json')):require;
const {chromium}=req('playwright');
(async()=>{
 const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true,args:['--no-sandbox']});
 try {
  const page=await browser.newPage(),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(process.env.PUI_WEB_URL || 'http://127.0.0.1:8868/pui/');await login(page);
  await page.getByRole('button',{name:'Table',exact:true}).click();
  const table=page.locator('.pui-Table');await table.locator('tbody tr').first().waitFor();
  // Choices are native controls immediately, without entering edit mode first.
  assert.equal(await table.locator('select').count(),2);
  const flat=async control=>assert.deepEqual(await control.evaluate(e=>{
    const s=getComputedStyle(e);return [s.outlineStyle,s.borderTopWidth,s.marginTop,s.marginRight,s.marginBottom,s.marginLeft,
      s.paddingTop,s.paddingRight,s.paddingBottom,s.paddingLeft];
  }),['none','0px','0px','0px','0px','0px','0px','0px','0px','0px']);
  const geometry=()=>table.evaluate(e=>[...e.querySelectorAll('table,tr,th,td')].map(cell=>{
    const r=cell.getBoundingClientRect();return [r.x,r.y,r.width,r.height];
  }));
  const choice=table.locator('tbody tr').first().locator('td').nth(3);
  await flat(choice.locator('select'));
  const cell=table.locator('tbody tr').first().locator('td').first();
  const before=await geometry();
  await cell.click();await flat(cell.locator('input'));
  assert.deepEqual(await geometry(),before,'Entering edit mode resized the table');
  await cell.locator('input').fill('A much longer draft that must scroll inside the existing cell');
  assert.deepEqual(await geometry(),before,'Typing resized the table');
  await cell.locator('input').press('Escape');
  assert.deepEqual(await geometry(),before,'Canceling changed the table size');
  const decorated=table.locator('tbody tr').nth(2).locator('td').first();
  await decorated.click();await flat(decorated.locator('input'));
  assert.equal(await decorated.locator('input').getAttribute('placeholder'),'Enter price');
  assert.deepEqual(await geometry(),before,'Decorations or placeholder resized the table');
  await decorated.locator('input').press('Escape');
  await cell.click();
  await cell.locator('input').fill('changed');await cell.locator('input').press('Enter');
  await page.getByText('A1: changed',{exact:true}).first().waitFor();
  await cell.locator('input').waitFor({state:'detached'});
  await cell.click();await cell.locator('input').fill('discard');await cell.locator('input').press('Escape');
  assert.equal(await cell.innerText(),'A1: changed');
  await choice.locator('select').selectOption({value:'3'});
  await page.getByText('Sides: 6',{exact:true}).waitFor();
  await page.waitForFunction(()=>document.querySelector('.pui-Table select')?.disabled===false);
  assert.equal(await choice.locator('select').inputValue(),'3');
  assert.equal(await choice.locator('select').evaluate(e=>e===document.activeElement),true);
  await flat(choice.locator('select'));
  await choice.locator('select').press('ArrowUp');
  await page.getByText('Sides: 5',{exact:true}).waitFor();
  const direction=table.locator('tbody tr').nth(1).locator('select');
  await direction.selectOption({label:'Counterclockwise'});
  await page.getByText('Direction: CCW',{exact:true}).waitFor();
  await page.getByRole('button',{name:'Table(Adapter)',exact:true}).click();
  await page.locator('.pui-Table').nth(1).waitFor();
  const number=page.locator('.pui-Table').first().locator('td').first();
  await number.click();await number.locator('input').fill('bad');await number.locator('input').press('Enter');
  await number.locator('[aria-invalid=true]').waitFor();
  await number.locator('input').fill('91');await number.locator('input').press('Tab');
  await page.waitForFunction(()=>[...document.querySelectorAll('.pui-Table')].every(t=>t.querySelector('td').textContent==='91'));
  await page.reload();await page.getByRole('button',{name:'Resume session',exact:true}).click();
  await page.locator('.pui-Table').nth(1).waitFor();
  assert.equal(await page.locator('.pui-Table').first().locator('td').first().innerText(),'91');
  await page.evaluate(async()=>{
    const {Renderer}=await import(document.querySelector('script[type=module]').src);
    const host=document.createElement('section');document.body.append(host);
    const actions=[];let sequence=10;
    const r=new Renderer(host,(type,body,done)=>{actions.push(body.data);done?.(sequence++);});
    const check=(value,message)=>{if(!value)throw Error(message);};
    const cell={token:'cell1',text:'One',editor:'choice',value:0,choices:['One','Two'],error:'',prefix:'',suffix:'',placeholder:''};
    const props={rows:[{id:'row1',cells:[cell]}],columns:['Choice'],column_header:true,row_headers:null,autofit:true};
    const node={id:'table',type:'Table',props,children:[],layout:{},style:{},bindings:{},events:{table:'event1'}};
    const root={id:'window',type:'Window',props:{title:'Choice tests'},children:[node],layout:{},style:{},bindings:{},events:{}};
    r.apply({mode:'snapshot',base_rev:null,rev:1,processed_seq:1,roots:[root],bindings:[],canvases:[]});
    const update=processed=>r.apply({mode:'patch',base_rev:r.rev,rev:r.rev+1,processed_seq:processed,
      ops:[{op:'patch_node',node_id:'table',field:'props',set:props,unset:[]}]});
    const select=host.querySelector('select');select.focus();
    select.dispatchEvent(new MouseEvent('click',{bubbles:true}));
    check(actions.at(-1).action==='click','Native select lost cell click callback');
    select.value='1';select.dispatchEvent(new Event('change',{bubbles:true}));
    check(actions.at(-1).action==='commit' && actions.at(-1).value===1,'Choice commit must send an index');
    check(select.disabled,'Pending choice was not disabled');
    update(1);
    check(select.value==='1' && select.disabled,'Unrelated update overwrote pending selection');
    cell.error='Rejected';update(sequence-1);
    check(!select.disabled && select.getAttribute('aria-invalid')==='true','Rejected choice cannot be corrected');
    select.value='0';select.dispatchEvent(new Event('change',{bubbles:true}));
    cell.error='';update(sequence-1);
    check(host.querySelector('select')===select && !select.disabled && document.activeElement===select,
      'Acknowledgement replaced select or lost keyboard focus');
    const sent=actions.length;
    cell.token='cell2';cell.choices=['New label','Other'];cell.value=1;update(sequence-1);
    check(select.value==='1' && select.options[1].textContent==='New label','Source update did not replace stale choices');
    check(actions.length===sent,'Rendering emitted a choice edit');
    cell.token='cell3';cell.editor=null;cell.value=null;cell.text='Read only';update(sequence-1);
    check(!host.querySelector('select') && host.querySelector('td').textContent==='Read only','Read-only cell kept an editor');
    r.canvases.destroy();host.remove();

    {
      // Table(selection=...): whole-row selection resolved by Python from a cell token.
      const host=document.createElement('section');document.body.append(host);
      const actions=[];let sequence=10;
      const r=new Renderer(host,(type,body,done)=>{actions.push(body.data);done?.(sequence++);});
      const cellOf=(token,editor=null)=>({token,text:token,editor,value:editor?token:null,choices:[],error:'',prefix:'',suffix:'',placeholder:''});
      const rows=Array.from({length:30},(_,i)=>({id:'row'+i,cells:[cellOf('c'+i,i===1?'text':null),i===2?null:cellOf('d'+i)]}));
      const props={rows,columns:['A','B'],column_header:true,row_headers:rows.map((_,i)=>'R'+i),autofit:true};
      const node={id:'table',type:'Table',props,children:[],layout:{},style:{},bindings:{},events:{table:'event1'}};
      const root={id:'window',type:'Window',props:{title:'Selection tests'},children:[node],layout:{},style:{},bindings:{},events:{}};
      r.apply({mode:'snapshot',base_rev:null,rev:1,processed_seq:1,roots:[root],bindings:[],canvases:[]});
      const update=(set,unset=[])=>r.apply({mode:'patch',base_rev:r.rev,rev:r.rev+1,processed_seq:sequence-1,
        ops:[{op:'patch_node',node_id:'table',field:'props',set,unset}]});
      const box=host.querySelector('.pui-Table'),body=box.querySelector('tbody');
      const marked=()=>[...body.rows].map((tr,i)=>tr.getAttribute('aria-selected')==='true'?i:null).filter(i=>i!==null);
      const click=(e,type='click')=>e.dispatchEvent(new MouseEvent(type,{bubbles:true}));
      check(!body.querySelector('[aria-selected]'),'Table without selection marked rows');
      click(body.rows[3].cells[0]);
      check(actions.length===0,'Row header click of a table without selection sent a message');
      click(body.rows[3].cells[1]);
      check(actions.length===1 && actions[0].action==='click','Plain cell click changed');
      update({selected:null,reveal:0});
      check(marked().length===0 && body.rows[0].getAttribute('aria-selected')==='false','Empty selection marked a row');
      update({selected:4,reveal:1});
      check(String(marked())==='4','Selected row was not marked');
      check(getComputedStyle(body.rows[4].cells[1]).backgroundColor!==getComputedStyle(body.rows[5].cells[1]).backgroundColor,
        'Selected row is not highlighted');
      let sent=actions.length;
      click(body.rows[6].cells[2]);
      check(actions.length===sent+1 && actions.at(-1).action==='click' && actions.at(-1).cell==='d6','Cell click must stay one click message');
      click(body.rows[2].cells[2]);
      check(actions.at(-1).action==='select' && actions.at(-1).cell==='c2','Blank cell did not select its row');
      click(body.rows[7].cells[0]);
      check(actions.at(-1).action==='select' && actions.at(-1).cell==='c7','Row header did not select its row');
      sent=actions.length;click(body.rows[4].cells[0]);
      check(actions.length===sent,'Selected row was selected again');
      click(body.rows[1].cells[1],'dblclick');
      const input=body.rows[1].querySelector('input');
      check(input && actions.at(-1).action==='dblclick','Double click no longer opens the editor');
      update({selected:1,reveal:2});
      check(body.rows[1].querySelector('input')===input && String(marked())==='1','Selecting a row dropped its editor');
      r.tables.finish('table');
      body.rows[1].cells[1].focus();
      body.rows[1].cells[1].dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true}));
      check(document.activeElement===body.rows[2].cells[1] && actions.at(-1).action==='select' && actions.at(-1).cell==='c2',
        'Arrow key did not select the next row');
      sent=actions.length;
      document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
      check(actions.length===sent,'Horizontal arrow sent a selection');
      const limit=document.createElement('style');limit.textContent='.pui-Table{max-height:120px !important}';host.append(limit);
      box.scrollTop=0;update({selected:25,reveal:3});
      const visible=i=>{const a=box.getBoundingClientRect(),b=body.rows[i].getBoundingClientRect();return b.top>=a.top-1 && b.bottom<=a.bottom+1;};
      check(box.scrollTop>0 && visible(25),'Changed selection was not scrolled into view');
      box.scrollTop=0;props.rows=[rows[29],...rows.slice(0,29)];props.row_headers=props.rows.map(row=>row.id);
      update({rows:props.rows,row_headers:props.row_headers,selected:26,reveal:3});
      check(box.scrollTop===0 && String(marked())==='26','Refresh with the same key moved the scroll position');
      update({},['selected','reveal']);
      check(!body.querySelector('[aria-selected]'),'Removing the selection left rows marked');
      r.canvases.destroy();host.remove();
    }
    {
      // An initial selection is revealed once the table has its laid-out size.
      const host=document.createElement('section');host.style.cssText='height:150px;display:flex;flex-direction:column';document.body.append(host);
      const r=new Renderer(host,()=>{});
      const rows=Array.from({length:40},(_,i)=>({id:'row'+i,cells:[{token:'c'+i,text:'c'+i,editor:null,value:null,choices:[],error:'',prefix:'',suffix:'',placeholder:''}]}));
      const node={id:'table',type:'Table',props:{rows,columns:['A'],column_header:false,row_headers:null,autofit:true,selected:35,reveal:1},
        children:[],layout:{},style:{},bindings:{},events:{table:'event1'}};
      const root={id:'window',type:'Window',props:{title:'Selection tests'},children:[node],layout:{},style:{},bindings:{},events:{}};
      r.apply({mode:'snapshot',base_rev:null,rev:1,processed_seq:1,roots:[root],bindings:[],canvases:[]});
      const box=host.querySelector('.pui-Table'),a=box.getBoundingClientRect(),b=box.querySelector('tbody').rows[35].getBoundingClientRect();
      check(box.scrollHeight>box.clientHeight,'Selection test table does not scroll');
      check(b.top>=a.top-1 && b.bottom<=a.bottom+1,'Initial selection was not scrolled into view');
      r.canvases.destroy();host.remove();
    }

    for(const autofit of [true,false])for(const [text,value,prefix,suffix] of [
      ['Price: $12345.67 USD','12345.67','Price: $',' USD'],
      ['A formatted display value','raw','',''],
      ['Two\nlines','raw','',''],
      ['','','',''],
    ]) {
      const host=document.createElement('section');document.body.append(host);
      const renderer=new Renderer(host,()=>{});
      const data={token:'value',text,value,editor:'text',choices:[],error:'',prefix,suffix,placeholder:'A long placeholder'};
      const node={id:'table',type:'Table',props:{rows:[{id:'row',cells:[data]}],columns:[''],
        column_header:false,row_headers:null,autofit},children:[],layout:{},style:{font_size_pt:18},bindings:{},events:{table:'event'}};
      const root={...node,id:'window',type:'Window',props:{title:'Size tests'},children:[node],events:{}};
      renderer.apply({mode:'snapshot',base_rev:null,rev:1,processed_seq:0,roots:[root],bindings:[],canvases:[]});
      const td=host.querySelector('td'),size=()=>{const r=td.getBoundingClientRect();return [r.width,r.height].join(',');};
      const before=size();renderer.tables.start('table',td);
      check(size()===before,`Editing resized ${JSON.stringify(text)} (autofit=${autofit})`);
      const input=td.querySelector('input');input.value='A very long replacement draft';
      input.dispatchEvent(new Event('input',{bubbles:true}));
      check(size()===before,'Long draft resized cell');
      renderer.tables.finish('table');
      check(size()===before,'Cancel resized cell');
      renderer.canvases.destroy();host.remove();
    }
  });
  assert.deepEqual(errors,[]);
  console.log('Table browser checks passed: permanent flat choices, keyboard selection/focus, padding-free shrinkable inputs, stable cell sizes, edits, cancel, validation, shared adapter, reconnect, row selection.');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
