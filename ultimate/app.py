import json
import os
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from pathlib import Path
from . import backends, score

MODELS = ["Transkun", "Basic Pitch", "MuScriptor small", "MuScriptor medium", "MuScriptor large", "MR-MT3", "MT3 PyTorch", "YourMT3"]

def backend_for(model):
    if model.startswith("MuScriptor"): return "muscriptor"
    if model in ("MR-MT3", "MT3 PyTorch", "YourMT3"): return "mt3"
    return {"Transkun": "transkun", "Basic Pitch": "basic-pitch"}[model]

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("UltimateTranscriber")
        self.geometry("1100x780")
        self.minsize(850, 620)
        self.events = queue.Queue(); self.busy = False; self.catalog = []; self.notes = []; self.stem_vars = {}
        self.audio = tk.StringVar(); self.output = tk.StringVar(value=str(backends.ROOT / 'outputs'))
        self.device = tk.StringVar(value="cpu"); self.search = tk.StringVar(); self.model = tk.StringVar()
        self.titlebar()
        tabs = ttk.Notebook(self); tabs.pack(fill="both", expand=True, padx=16, pady=8)
        self.separate = ttk.Frame(tabs, padding=14); self.transcribe = ttk.Frame(tabs, padding=14); self.editor = ttk.Frame(tabs, padding=14)
        tabs.add(self.separate, text="  1  Separate  "); tabs.add(self.transcribe, text="  2  Transcribe  "); tabs.add(self.editor, text="  3  Score cleanup  ")
        self.make_separate(); self.make_transcribe(); self.make_editor()
        bottom = ttk.Frame(self, padding=(16, 0, 16, 12)); bottom.pack(fill='x')
        ttk.Label(bottom, text="ACTIVITY", font=('Segoe UI', 9, 'bold')).pack(anchor='w')
        self.logview = tk.Text(bottom, height=7, wrap='word', bg='#17212b', fg='#d9e7ea', insertbackground='white'); self.logview.pack(fill='x')
        self.after(100, self.poll)

    def titlebar(self):
        bar = tk.Frame(self, bg='#172d37', padx=20, pady=14); bar.pack(fill='x')
        tk.Label(bar, text='ULTIMATE / TRANSCRIBER', font=('Segoe UI', 16, 'bold'), bg='#172d37', fg='#f3f5ef').pack(anchor='w')
        tk.Label(bar, text='Separate sound. Compare models. Shape the score.', font=('Segoe UI', 10), bg='#172d37', fg='#a8c6c6').pack(anchor='w')
        common = ttk.Frame(self, padding=(16,8)); common.pack(fill='x')
        ttk.Label(common, text='Audio').grid(row=0,column=0,sticky='w'); ttk.Entry(common,textvariable=self.audio).grid(row=0,column=1,sticky='ew',padx=8)
        ttk.Button(common,text='Browse…',command=lambda:self.choose_file(self.audio, [('Audio','*.wav *.mp3 *.flac *.ogg *.m4a'),('All files','*.*')])).grid(row=0,column=2)
        ttk.Label(common,text='Output').grid(row=1,column=0,sticky='w'); ttk.Entry(common,textvariable=self.output).grid(row=1,column=1,sticky='ew',padx=8)
        ttk.Button(common,text='Browse…',command=self.choose_output).grid(row=1,column=2)
        ttk.Label(common,text='Device').grid(row=0,column=3,padx=(16,4)); ttk.Combobox(common,textvariable=self.device,values=['cpu','auto','cuda','mps','xpu'],state='readonly',width=9).grid(row=0,column=4)
        common.columnconfigure(1,weight=1)

    def choose_file(self, var, types):
        path = filedialog.askopenfilename(filetypes=types)
        if path: var.set(path)
    def choose_output(self):
        path = filedialog.askdirectory()
        if path: self.output.set(path)
    def log(self, text): self.events.put(('log',text))
    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == 'log': self.logview.insert('end',value); self.logview.see('end')
                elif kind == 'done': self.busy=False
                elif kind == 'catalog': self.catalog=value; self.filter_catalog()
                elif kind == 'error': messagebox.showerror('UltimateTranscriber',value)
        except queue.Empty: pass
        self.after(100,self.poll)
    def task(self, action):
        if self.busy: messagebox.showinfo('Busy','Wait for the current operation to finish.'); return
        self.busy=True
        def work():
            try: action(); self.log('\nFinished.\n')
            except Exception as exc: self.log('\nERROR: '+str(exc)+'\n'); self.events.put(('error',str(exc)))
            finally: self.events.put(('done',None))
        threading.Thread(target=work,daemon=True).start()
    def install(self,name):
        def work():
            for cmd in backends.setup_commands(name): backends.run(cmd,self.log)
        self.task(work)
    def require_audio(self):
        path=Path(self.audio.get())
        if not path.is_file(): raise ValueError('Choose an existing audio file first.')
        out=Path(self.output.get()); out.mkdir(parents=True,exist_ok=True)
        return path,out
    def make_separate(self):
        row=ttk.Frame(self.separate); row.pack(fill='x')
        ttk.Button(row,text='Install pymss',command=lambda:self.install('pymss')).pack(side='left')
        ttk.Button(row,text='Refresh catalog',command=self.load_catalog).pack(side='left',padx=6)
        ttk.Label(row,text='Search').pack(side='left',padx=(20,5)); ttk.Entry(row,textvariable=self.search).pack(side='left',fill='x',expand=True)
        self.search.trace_add('write',lambda *_: self.filter_catalog())
        self.catalog_view=ttk.Treeview(self.separate,columns=('type','stem','category'),show='tree headings',height=9)
        for col,label,width in [('#0','Model',310),('type','Architecture',160),('stem','Target stem',130),('category','Category',180)]: self.catalog_view.heading(col,text=label); self.catalog_view.column(col,width=width)
        self.catalog_view.pack(fill='both',expand=True,pady=8)
        self.catalog_view.bind('<<TreeviewSelect>>',self.catalog_selected)
        opts=ttk.Frame(self.separate); opts.pack(fill='x')
        ttk.Label(opts,text='Selected model').pack(side='left'); ttk.Entry(opts,textvariable=self.model).pack(side='left',fill='x',expand=True,padx=8)
        ttk.Button(opts,text='Download model',command=self.download_model).pack(side='left',padx=4)
        ttk.Button(opts,text='Separate',command=self.run_separation).pack(side='left')
        self.stem_row=ttk.Frame(self.separate); self.stem_row.pack(fill='x',pady=6)
        ttk.Label(self.stem_row,text='Select a catalog model to choose stems.').pack(side='left')
    def catalog_selected(self,event):
        selection=self.catalog_view.selection()
        if selection:
            name=self.catalog_view.item(selection[0],'text'); self.model.set(name)
            for widget in self.stem_row.winfo_children(): widget.destroy()
            self.stem_vars = {}
            entry=next((x for x in self.catalog if x.get('name') == name), {})
            stems=[x.strip() for x in (entry.get('target_stem') or '').split('/') if x.strip()]
            ttk.Label(self.stem_row,text='Save stems: ').pack(side='left')
            for stem in stems:
                var=tk.BooleanVar(value=True); self.stem_vars[stem]=var
                ttk.Checkbutton(self.stem_row,text=stem,variable=var).pack(side='left')
            if not stems: ttk.Label(self.stem_row,text='Catalog does not list stems; all outputs will be saved.').pack(side='left')
    def filter_catalog(self):
        for item in self.catalog_view.get_children(): self.catalog_view.delete(item)
        query=self.search.get().lower()
        for entry in self.catalog:
            if query in json.dumps(entry).lower(): self.catalog_view.insert('', 'end', text=entry.get('name',''),values=(entry.get('model_type') or entry.get('architecture'),entry.get('target_stem'),entry.get('category_path') or entry.get('primary_category')))
    def load_catalog(self):
        def work():
            cmd=[str(backends.executable('pymss','pymss')),'list','--json']
            result=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',check=True,env={**os.environ, 'PYTHONUTF8':'1'},creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.events.put(('catalog',json.loads(result.stdout))); self.log('Catalog loaded.\n')
        self.task(work)
    def download_model(self):
        name=self.model.get().strip()
        if not name: messagebox.showerror('Model','Select a model first.'); return
        self.task(lambda:backends.run([str(backends.executable('pymss','pymss')),'download',name],self.log))
    def run_separation(self):
        try: audio,out=self.require_audio(); name=self.model.get().strip(); device=self.device.get(); assert name
        except Exception: messagebox.showerror('Separate','Choose an audio file and model.'); return
        stems=[stem for stem,var in self.stem_vars.items() if var.get()]
        if self.stem_vars and not stems: messagebox.showerror('Stems','Select at least one stem.'); return
        self.task(lambda:backends.run([str(backends.python_for('pymss')),str(backends.ROOT/'ultimate'/'separate_worker.py'),name,str(audio),str(out),device,*stems],self.log))
    def make_transcribe(self):
        ttk.Label(self.transcribe,text='Select one or more engines to compare. Each writes to its own folder.',font=('Segoe UI',10)).pack(anchor='w')
        self.model_list=tk.Listbox(self.transcribe,selectmode='multiple',height=8,exportselection=False); self.model_list.pack(fill='both',expand=True,pady=8)
        for model in MODELS: self.model_list.insert('end',model)
        row=ttk.Frame(self.transcribe); row.pack(fill='x')
        ttk.Button(row,text='Install selected engines',command=self.install_selected).pack(side='left')
        ttk.Button(row,text='Transcribe selected',command=self.run_transcription).pack(side='left',padx=8)
        ttk.Label(self.transcribe,text='MuScriptor weights are non-commercial. Basic Pitch device selection follows its installed runtime.').pack(anchor='w',pady=8)
    def selected_models(self): return [MODELS[i] for i in self.model_list.curselection()]
    def install_selected(self):
        names=list(dict.fromkeys(backend_for(m) for m in self.selected_models()))
        if not names: messagebox.showerror('Engines','Select at least one engine.'); return
        def work():
            for name in names:
                for cmd in backends.setup_commands(name): backends.run(cmd,self.log)
        self.task(work)
    def run_transcription(self):
        try: audio,out=self.require_audio()
        except Exception as e: messagebox.showerror('Audio',str(e)); return
        models=self.selected_models(); device=self.device.get()
        if not models: messagebox.showerror('Engines','Select at least one engine.'); return
        def work():
            errors=[]
            for model in models:
                folder=out / model.replace(' ','_'); folder.mkdir(parents=True,exist_ok=True)
                try: backends.run(backends.command_for(model,audio,folder/(audio.stem+'.mid'),device),self.log)
                except Exception as e: errors.append(model+': '+str(e)); self.log(errors[-1]+'\n')
            if errors: raise RuntimeError('\n'.join(errors))
        self.task(work)
    def make_editor(self):
        controls=ttk.Frame(self.editor); controls.pack(fill='x')
        self.midi_path=tk.StringVar(); ttk.Button(controls,text='Open MIDI…',command=self.open_midi).grid(row=0,column=0)
        ttk.Label(controls,textvariable=self.midi_path).grid(row=0,column=1,columnspan=7,sticky='w',padx=8)
        self.minimum=tk.StringVar(value='0.1'); self.velocity=tk.StringVar(value='20'); self.grid=tk.StringVar(value='0.25'); self.strength=tk.StringVar(value='1'); self.split=tk.StringVar(value=''); self.poly=tk.StringVar(value='0'); self.bpm=tk.StringVar(value='120')
        for col,(label,var) in enumerate([('Min beats',self.minimum),('Min velocity',self.velocity),('Grid beats',self.grid),('Strength 0–1',self.strength),('Hand split MIDI',self.split),('Max voices',self.poly),('Export BPM',self.bpm)]):
            ttk.Label(controls,text=label).grid(row=1,column=col,sticky='w',padx=3,pady=(10,0)); ttk.Entry(controls,textvariable=var,width=12).grid(row=2,column=col,padx=3)
        row=ttk.Frame(self.editor); row.pack(fill='x',pady=8)
        ttk.Button(row,text='Preview cleanup',command=self.preview).pack(side='left')
        ttk.Button(row,text='Export MIDI…',command=lambda:self.export(False)).pack(side='left',padx=6)
        ttk.Button(row,text='Export MusicXML…',command=lambda:self.export(True)).pack(side='left')
        self.table=ttk.Treeview(self.editor,columns=('pitch','start','duration','velocity','track'),show='headings')
        for c in ('pitch','start','duration','velocity','track'): self.table.heading(c,text=c.title()); self.table.column(c,width=90)
        self.table.pack(fill='both',expand=True)
        self.table.bind('<Double-1>', self.edit_note)
        ttk.Label(self.editor,text='Double-click a note to edit it. Grid 0 disables quantization; max voices 0 keeps all voices.').pack(anchor='w')
    def open_midi(self):
        path=filedialog.askopenfilename(filetypes=[('MIDI','*.mid *.midi')])
        if path:
            try: self.notes=score.read_midi(path); self.midi_path.set(path); self.preview()
            except Exception as e: messagebox.showerror('MIDI',str(e))
    def cleaned(self):
        strength=float(self.strength.get()); grid=float(self.grid.get()); bpm=float(self.bpm.get())
        if not 0 <= strength <= 1 or grid < 0 or bpm <= 0: raise ValueError('Use a positive BPM, nonnegative grid and strength between 0 and 1.')
        return score.clean(self.notes,float(self.minimum.get()),int(self.velocity.get()),grid,strength,int(self.split.get()) if self.split.get().strip() else None,int(self.poly.get()))
    def preview(self):
        try:
            notes=self.cleaned()
            for item in self.table.get_children(): self.table.delete(item)
            for n in notes[:2000]: self.table.insert('', 'end',values=(n.pitch,round(n.start,3),round(n.duration,3),n.velocity,n.track))
            self.log(f'Preview: {len(notes)} notes (showing up to 2,000).\n')
        except Exception as e: messagebox.showerror('Cleanup',str(e))
    def edit_note(self, event):
        item=self.table.identify_row(event.y)
        if not item: return
        index=self.table.index(item)
        notes=self.cleaned()
        if index >= len(notes): return
        n=notes[index]
        text=simpledialog.askstring('Edit note', 'Pitch, start (beats), duration (beats), velocity, part',
                                    initialvalue=f'{n.pitch}, {n.start}, {n.duration}, {n.velocity}, {n.track}', parent=self)
        if text is None: return
        try:
            pitch,start,duration,velocity,track=[x.strip() for x in text.split(',')]
            changed=score.Note(int(pitch),float(start),float(duration),int(velocity),int(track))
            if not (0 <= changed.pitch <= 127 and 0 <= changed.velocity <= 127 and changed.start >= 0 and changed.duration > 0 and changed.track >= 0):
                raise ValueError('Values are outside the valid range.')
            notes[index]=changed
            self.notes=notes
            self.preview()
        except Exception as exc: messagebox.showerror('Edit note',str(exc))
    def export(self,xml):
        try:
            notes=self.cleaned()
            if not notes: raise ValueError('Open a MIDI with notes first.')
            path=filedialog.asksaveasfilename(defaultextension='.musicxml' if xml else '.mid',filetypes=[('MusicXML','*.musicxml')] if xml else [('MIDI','*.mid')])
            if path:
                (score.save_musicxml if xml else score.save_midi)(notes,path,float(self.bpm.get())); self.log('Saved '+path+'\n')
        except Exception as e: messagebox.showerror('Export',str(e))
