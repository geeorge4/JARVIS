"""HTML front end over the existing Tk event loop. Local authenticated bridge only."""
import json
import os
import queue
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request,urlopen,build_opener,ProxyHandler

ROOT=Path(__file__).resolve().parent
LOCAL=build_opener(ProxyHandler({}))

def orb_state(app):
    speech=getattr(getattr(app,'assistant',None),'speech',None)
    speaking=getattr(speech,'speaking',None)
    if speaking is not None and speaking.is_set():return 'speaking'
    if getattr(app,'background_recording',False) or (app.busy and 'Слуш' in app.status.get()):return 'listening'
    return 'thinking' if app.busy else 'idle'

class Shell:
    def __init__(self,app):
        self.app=app;self.actions=queue.Queue();self.lock=threading.Lock();self.snapshot={};self.messages=[];self.preview='';self.revision=0;self.show_id=0;self.md_source='';self.md_revision=0;self.stopped=False
        self.original_show=app.show;self.original_quit=app.quit
        old_transcript=app.transcript;old_preview=app.answer_preview
        def transcript(text):
            old_transcript(text)
            role='assistant' if text.startswith('Джарвис: ') else 'user' if text.startswith('Ты: ') else 'system'
            content=text.split(': ',1)[1] if role!='system' else text
            self.messages.append({'role':role,'text':content});self.messages=self.messages[-200:];self.preview='';self.revision+=1
        def preview(text=''):
            old_preview(text);self.preview=text;self.revision+=1
        app.transcript=transcript;app.answer_preview=preview
        app.show=self.show;app.quit=self.quit
        self.token=secrets.token_urlsafe(32)
        shell=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                if self.headers.get('Authorization')!='Bearer '+shell.token:
                    self.send_error(403);return
                try:
                    size=int(self.headers.get('Content-Length','0'))
                    if not 0<size<=2_500_000: self.send_error(413);return
                    data=json.loads(self.rfile.read(size));action=data.get('action')
                    if action=='state':
                        from markdown_view import render
                        with shell.lock: result=dict(shell.snapshot)
                        if data.get('revision')!=result.get('revision'):
                            result['messages']=[dict(m,html=render(m['text']) if m['role']!='user' else '') for m in result.get('messages',[])]
                            result['preview_html']=render(result.get('preview',''))
                        else:
                            result.pop('messages',None);result.pop('preview',None)
                    elif action=='render':
                        from markdown_view import render
                        result={'html':render(str(data.get('text',''))[:500_000])}
                    elif action in {'send','native','voice','wake','game','eco','stop','mic','import_md','save_md','save_html','export_chat','draft','copy','quit'}:
                        shell.actions.put(data);result={'accepted':True}
                    else:self.send_error(400);return
                    body=json.dumps(result,ensure_ascii=False).encode('utf-8')
                    self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
                except (ValueError,TypeError,KeyError):self.send_error(400)
                except (BrokenPipeError,ConnectionResetError):pass
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.daemon_threads=True
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        env=dict(os.environ,JARVIS_HTML_TOKEN=self.token,JARVIS_HTML_PORT=str(self.server.server_address[1]))
        executable=Path(sys.executable)
        if executable.name.lower()=='python.exe' and executable.with_name('pythonw.exe').exists():executable=executable.with_name('pythonw.exe')
        self.process=subprocess.Popen([str(executable),str(ROOT/'html_shell.py'),'--window'],env=env,cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        app.root.withdraw();app.hidden=True
        self.pump()

    def show(self): self.show_id+=1
    def quit(self):
        self.stopped=True
        self.server.shutdown();self.server.server_close()
        if self.process.poll() is None:self.process.terminate()
        self.original_quit()

    def pump(self):
        if self.stopped:return
        app=self.app
        if self.process.poll() is not None:
            self.stopped=True;self.server.shutdown();self.server.server_close()
            app.show=self.original_show;app.quit=self.original_quit;self.original_show()
            app.status.set('HTML-окно завершилось. Доступен классический интерфейс.');return
        try:
            while True:
                data=self.actions.get_nowait()
                try:self.action(data)
                except Exception as exc:app.status.set('Не удалось выполнить действие: '+str(exc))
                if self.stopped:return
        except queue.Empty:pass
        if self.stopped:return
        import product
        with self.lock:
            self.snapshot={'version':product.VERSION,'channel':'stable','revision':self.revision,'messages':list(self.messages),'preview':self.preview,'busy':app.busy,'status':app.status.get(),'orb_state':orb_state(app),'animation_paused':bool(app.game_mode or getattr(app,'guard_paused',False)),'wake':app.wake_enabled,'voice':app.voice_output,'game':app.game_mode,'eco':app.chat_eco_var.get(),'show_id':self.show_id,'draft':app.entry.get(),'commands':app.filtered_commands,'md_source':self.md_source,'md_revision':self.md_revision}
        app.root.after(150,self.pump)

    def action(self,data):
        app=self.app;action=data['action']
        if action=='send':
            text=str(data.get('text','')).strip()[:32000]
            if text and not app.busy:app.run_action(text)
        elif action=='draft':
            app.entry.delete(0,'end');app.entry.insert(0,str(data.get('text',''))[:32000]);app.schedule_draft()
        elif action=='copy':
            app.root.clipboard_clear();app.root.clipboard_append(str(data.get('text',''))[:500_000]);app.status.set('Текст скопирован.')
        elif action=='mic':app.submit(True)
        elif action=='stop':app.stop_speech()
        elif action=='wake':app.toggle_wake()
        elif action=='voice':app.sound_var.set(not app.voice_output);app.sync_settings()
        elif action=='eco':app.chat_eco_var.set(not app.chat_eco_var.get());app.save_chat_eco()
        elif action=='game':app.set_game_mode(not app.game_mode)
        elif action=='native':
            page=data.get('page','Настройки')
            if page in app.pages:self.original_show();app.page(page)
            elif page=='Раскидки CS2':app.open_lineups()
        elif action=='quit':self.quit()
        elif action=='export_chat':
            from tkinter import filedialog
            path=filedialog.asksaveasfilename(parent=app.root,title='Экспорт Markdown',defaultextension='.md',initialfile='JARVIS-chat.md',filetypes=[('Markdown','*.md')])
            if path:
                content='\n\n'.join('## '+('Ты' if m['role']=='user' else 'JARVIS')+'\n\n'+m['text'] for m in self.messages)
                try:Path(path).write_text(content,encoding='utf-8');app.status.set('Переписка сохранена в Markdown.')
                except OSError as exc:app.status.set('Экспорт: '+str(exc))
        elif action in {'import_md','save_md','save_html'}:
            from tkinter import filedialog
            try:
                if action=='import_md':
                    path=filedialog.askopenfilename(parent=app.root,title='Открыть Markdown',filetypes=[('Markdown','*.md *.markdown'),('Текст','*.txt')])
                    if path:
                        if Path(path).stat().st_size>500_000:raise ValueError('Выбери текстовый файл до 500 КБ.')
                        self.md_source=Path(path).read_text('utf-8-sig');self.md_revision+=1
                else:
                    html=action=='save_html';ext='.html' if html else '.md'
                    path=filedialog.asksaveasfilename(parent=app.root,title='Сохранить Markdown',defaultextension=ext,initialfile='JARVIS-document'+ext,filetypes=[('Документ','*'+ext)])
                    if path:
                        text=str(data.get('text',''))[:500_000]
                        if html:
                            from markdown_view import export_html
                            text=export_html(text)
                        Path(path).write_text(text,'utf-8');app.status.set('Документ сохранён.')
            except (OSError,ValueError) as exc:app.status.set(str(exc))

def attach(app):
    # Fail before hiding the classic UI when runtime dependencies are missing.
    import webview
    from markdown_view import render
    render('**JARVIS**')
    app.html_shell=Shell(app)

def run_window():
    import webview
    token=os.environ.pop('JARVIS_HTML_TOKEN');port=int(os.environ.pop('JARVIS_HTML_PORT'))
    class Api:
        def __init__(self):self._window=None;self._show=-1;self._max=False
        def request(self,data):
            req=Request(f'http://127.0.0.1:{port}/',data=json.dumps(data).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method='POST')
            with LOCAL.open(req,timeout=10) as response:result=json.load(response)
            if data.get('action')=='state' and result.get('show_id',0)!=self._show:
                self._show=result.get('show_id',0);self._window.show();self._window.restore()
            return result
        def minimize(self):self._window.minimize()
        def hide(self):self._window.hide()
        def maximize(self):
            self._window.restore() if self._max else self._window.maximize();self._max=not self._max
        def link(self,url):
            if str(url).startswith(('https://','http://','mailto:')):
                import webbrowser
                webbrowser.open(url)
    api=Api();api._window=webview.create_window('JARVIS 3.0',html=(ROOT/'assets'/'jarvis.html').read_text('utf-8'),js_api=api,width=1220,height=820,min_size=(850,600),frameless=True,easy_drag=False,background_color='#10151f')
    def close_to_tray():api._window.hide();return False
    api._window.events.closing+=close_to_tray
    webview.start()

if __name__=='__main__':run_window()
