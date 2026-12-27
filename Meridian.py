import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import engine as e
import os,json,threading,traceback,re,queue,ctypes
from PIL import Image,ImageTk

ctypes.windll.user32.SetProcessDPIAware()
win=tk.Tk()
win.title('Meridian  •  1.2')
win.resizable(False,False)
mutex=ctypes.windll.kernel32.CreateMutexW(None,False,'Local\\MeridianLauncher1')
if ctypes.windll.kernel32.GetLastError()==183:
    messagebox.showinfo('Meridian','Лаунчер уже открыт')
    raise SystemExit
e.base.mkdir(exist_ok=True,parents=True)
prefs=e.base/'profile.json'
skin=e.base/'skin.png'
settings=json.loads(prefs.read_bytes()) if prefs.exists() else {}
bg='#111924'
gold='#ffbc74'
fg='#fff4db'
muted='#adc0ce'
win.configure(bg=bg)
def label(text,size=11,color=fg):
    return tk.Label(win,text=text,font=('Segoe UI',size),bg=bg,fg=color)
def button(text,fn):
    return tk.Button(win,text=text,command=fn,bg='#263548',fg=fg,activebackground='#394f68',activeforeground=fg,bd=0,padx=15,pady=8,font=('Segoe UI',11,'bold'),cursor='hand2')
banner=tk.Canvas(win,width=620,height=142,highlightthickness=0)
banner.pack()
for y in range(142):
    banner.create_line(0,y,620,y,fill='#%02x%02x%02x'%(35+y,37+y//2,67+y//3))
banner.create_oval(440,26,526,112,fill=gold,outline='')
for offset,c in [(0,'#563c58'),(29,'#312b43'),(51,bg)]:
    for x in range(0,620,6):
        y=60+offset+abs((x+offset*4)%190-95)//2
        banner.create_rectangle(x,y, x+6,150,fill=c,outline='')
banner.create_text(32,51,text='MERIDIAN',anchor='w',font=('Segoe UI',30,'bold'),fill=fg)
banner.create_text(35,94,text='Minecraft 1.21.1   /   NeoForge 21.1.268',anchor='w',font=('Segoe UI',11),fill=fg)
panel=tk.Frame(win,bg=bg,width=620,height=252)
panel.pack()
def place(widget,x,y,w,h):
    widget.place(in_=panel,x=x,y=y,width=w,height=h)
    return widget
preview=place(label('◇',40,gold),26,14,132,230)
def refresh():
    if not skin.exists():
        preview.config(image='')
        return
    img=Image.open(skin).convert('RGBA')
    out=Image.new('RGBA',(16,32))
    for x,y,w,h,a,b,c,d in [(4,0,8,8,8,8,40,8),(4,8,8,12,20,20,20,36),(0,8,4,12,44,20,44,36),(12,8,4,12,36,52,52,52),(4,20,4,12,4,20,4,36),(8,20,4,12,20,52,4,52)]:
        for i,j in [(a,b),(c,d)]:out.alpha_composite(img.crop((i,j,i+w,j+h)),(x,y))
    preview.pic=ImageTk.PhotoImage(out.resize((112,224),Image.Resampling.NEAREST))
    preview.config(image=preview.pic)
def choose():
    path=filedialog.askopenfilename(filetypes=[('Скин PNG','*.png')])
    if not path:return
    try:
        with Image.open(path) as im:
            if im.format!='PNG' or im.size!=(64,64): raise ValueError('Выберите PNG размером 64 × 64')
            pic=im.convert('RGBA')
        pic.save(skin)
        refresh()
    except Exception as ex:messagebox.showerror('Скин',str(ex))
def reset():
    skin.unlink(missing_ok=True)
    refresh()
refresh()
place(label('Локальный ник',11,muted),180,16,130,27)
nick=place(tk.Entry(win,font=('Segoe UI',15),bg='#263548',fg=fg,insertbackground=fg,relief='flat'),188,50,245,39)
nick.insert(0,settings.get('name','Player'))
place(label('Память, ГБ',11,muted),455,16,100,27)
ram=place(ttk.Combobox(win,values=[4,5,6,7,8,9,10,12,16],state='readonly',font=('Segoe UI',13)),461,50,113,39)
ram.set(settings.get('ram',6))
pick=place(button('Выбрать PNG',choose),188,114,205,42)
clear=place(button('Сбросить',reset),405,114,169,42)
place(label('Скин 64 × 64 виден на этом ПК',10,muted),178,158,250,31)
folder=place(button('Открыть папку лаунчера',lambda:os.startfile(e.base)),188,203,386,39)

events=queue.Queue()
e.say=events.put
busy=False
def work(name,memory):
    try:
        e.install(name,skin if skin.exists() else None)
        java=e.engine()
        e.launch(java,name,memory)
        events.put(('Готово к запуску',False))
    except Exception as ex:
        (e.base/'error.log').write_text(traceback.format_exc(),encoding='utf-8')
        events.put((str(ex)[:350],True))
def lock(value):
    global busy
    busy=value
    for w in (pick,clear,play,nick,ram):
        w.config(state='disabled' if value else ('readonly' if w==ram else 'normal'))
    play.config(text='Запуск и игра…' if value else 'Играть')
def start():
    name=nick.get().strip()
    if not re.fullmatch('[a-zA-Z0-9_]{3,16}',name) or re.fullmatch('CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]',name,re.I):
        messagebox.showerror('Ник','Введите 3–16 латинских букв, цифр или знаков _. Системные имена Windows недоступны.')
        return
    memory=int(ram.get())
    prefs.write_text(json.dumps(dict(name=name,ram=memory)))
    lock(True)
    status.config(text='Проверка сборки Meridian…')
    bar.start()
    threading.Thread(target=work,args=(name,memory),daemon=True).start()
def poll():
    while not events.empty():
        msg=events.get()
        if isinstance(msg,tuple):
            lock(False)
            bar.stop()
            if msg[1]: messagebox.showerror('Meridian',msg[0]+'\nПодробности в папке лаунчера · error.log')
            msg='Можно повторить запуск' if msg[1] else msg[0]
        status.config(text=msg)
    win.after(150,poll)
bar=ttk.Progressbar(win,mode='indeterminate',length=546)
bar.pack()
status=label('Автообновление из полного комплекта Kwerd-u (v1.0.2-full)',10,muted)
status.pack(pady=10)
play=button('Играть',start)
play.config(bg=gold,fg=bg,activebackground='#ffd49a',activeforeground=bg,font=('Segoe UI',15,'bold'))
play.pack(fill='x',padx=36,pady=(0,30))
win.protocol('WM_DELETE_WINDOW',lambda:messagebox.showinfo('Meridian','Дождитесь завершения установки или закройте Minecraft.') if busy else win.destroy())
poll()
if '--check' in e.sys.argv:
    win.withdraw()
    win.update_idletasks()
    assert play.winfo_reqwidth()>0 and callable(e.sync_pack) and callable(e.update_files) and callable(e.install)
    win.after(50,win.destroy)
win.mainloop()
