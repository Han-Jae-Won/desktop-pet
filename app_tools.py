"""App 의 프로그램 실행·bash·인터넷·캡처"""
import os
import threading
import tkinter as tk
import traceback

import capture as cap
import chatbot as bot
import extras as ex
import llm
import net
import shell


BASH_WINDOW_AFTER = 1500     # ms. 이보다 오래 걸리면 출력 창을 엶
BASH_LONG_LINES = 15         # 출력이 이만큼 넘으면 대화 대신 창에서
BASH_LONG_CHARS = 1200


class ToolsMixin:
    """App 의 일부: 프로그램 실행·bash·인터넷·캡처"""

    def run_program(self, it, tell=False):
        """등록한 프로그램 실행. 실행 담당(없으면 다른 친구)이 말해 줌. 반환: 문제(문자열) 또는 None.
        tell: 문제가 있으면 트레이 알림으로도 알림 (메뉴에서 실행했을 때)."""
        if it.get("kind") == "shell" and it.get("mode") == "output":     # 결과를 실행 담당 대화 창에
            p = self.role_pet("run") or self.super_pet() or self.pick_holder()
            cwd = os.path.expandvars(it["cwd"]) if it["cwd"] else None
            if cwd and not os.path.isdir(cwd):
                why = f"'{it['name']}'의 작업 폴더를 찾을 수 없어요: {cwd}"
            elif not p:
                why = "결과를 보여 줄 친구가 화면에 없어요."
            else:
                msg = self.start_bash(it["cmd"], p, kind=it["shell"], cwd=cwd)
                why = None if msg.startswith("실행 중") else msg
                if not why:
                    p.say(f"{it['name']} 실행 중… 결과는 대화 창에!", 90)
            if why and tell:
                self.notify(why, "데스크톱 펫 - 프로그램 실행")
            return why
        why = self.programs.run(it)
        why = bot.josa(why) if why else None
        p = self.role_pet("run") or self.pick_holder()
        if p:
            if p.act == "sleep":
                p.clear_bubble()
                p.act, p.act_ticks = "idle", 30
            p.say(why.split(":")[0] if why else f"{it['name']} 실행!", 110 if why else 80)
            if not why:
                p.start_sig()
        if why and tell:
            self.notify(why, "데스크톱 펫 - 프로그램 실행")
        return why

    # ----- bash 명령 (shell.py)
    def start_bash(self, cmd, pet, worker=None, kind="bash", cwd=None):
        """bash 명령을 뒤에서 실행하고 끝나면 그 대화에 출력을 적음. 반환: 바로 할 대답."""
        if self.bash_job:
            return f"아직 다른 명령이 돌고 있어요: {self.bash_job.command}\n'bash 중지'라고 하면 멈춰요."
        self.bash_out = []                            # 출력 창이 열리기 전까지 모아 둠
        holder = {}

        def progress(chunk):                          # 작업 스레드 -> tk 스레드
            self.tasks.put(lambda: self.bash_progress(holder.get("job"), chunk))
        try:
            # 작업 스레드에서 끝나므로 tk 스레드로 넘김
            self.bash_job = holder["job"] = shell.Job(
                cmd, lambda job: self.tasks.put(lambda: self.bash_done(job, pet, worker)), progress=progress,
                kind=kind, cwd=cwd)
        except OSError as e:
            return str(e) if isinstance(e, FileNotFoundError) else f"bash를 실행하지 못했어요: {e.strerror or e}"
        job = self.bash_job
        self.root.after(BASH_WINDOW_AFTER, lambda: self.bash_show_window(job) if self.bash_job is job else None)
        return f"실행 중이에요… (최대 {shell.TIMEOUT}초, 'bash 중지'로 멈춤. 오래 걸리면 출력 창이 열려요)"

    def bash_show_window(self, job):
        """출력 창을 열고 지금까지 나온 출력을 채움."""
        w = self.open_window("bash")
        if w.job is not job:
            w.start(job, "".join(self.bash_out))
        return w

    def bash_progress(self, job, chunk):
        if job is None or job is not self.bash_job:
            return
        w = self.ui_windows.get("bash")
        if w and w.alive() and w.job is job:
            w.append(job, chunk)
        else:
            self.bash_out.append(chunk)
            del self.bash_out[:-400]

    def stop_bash(self):
        job = self.bash_job
        if job:
            threading.Thread(target=job.kill, daemon=True).start()
        return bool(job)

    def bash_done(self, job, pet, worker=None):
        if self.bash_job is job:
            self.bash_job = None
        ok = job.code == 0 and not job.why
        w = self.ui_windows.get("bash")
        long = job.output.count("\n") >= BASH_LONG_LINES or len(job.output) > BASH_LONG_CHARS
        if long and not (w and w.alive() and w.job is job):
            w = self.bash_show_window(job)            # 출력이 길면 창에서 보여 줌
        if w and w.alive() and w.job is job:
            w.finish(job)
        report = job.report()
        if long:
            head = report.split("\n")[:2]
            report = "\n".join(head) + f"\n(출력이 {job.output.count(chr(10)) + 1}줄이라 'bash 출력' 창에 보여 드렸어요)"
        self.chat_post(pet, worker, report, "명령 끝!" if ok else "명령이 실패했거나 멈췄어",
                       "데스크톱 펫 - bash")

    def set_llm(self, on, pet=None):
        """로컬 AI 켜기·끄기. 켤 땐 서버에 붙는지 뒤에서 확인하고 결과를 알려 줌."""
        self.settings["llm_on"] = bool(on)
        self.save_settings()
        for w in list(self.chats.values()):
            if w.alive() and hasattr(w, "update_ai_badge"):
                w.update_ai_badge()
        self.tray.update_menu()
        if not on:
            return
        url = self.settings.get("llm_url", "")

        def told(result, why):
            if why:
                text = f"🤖 {why}\n(로컬 AI 는 켜 둔 채예요. 서버를 켠 뒤 다시 물어보세요. 주소: {url})"
                short = "로컬 AI 서버에 붙지 못했어요."
            else:
                model = self.settings.get("llm_model") or (result[0] if result else "")
                text = f"🤖 로컬 AI 연결 확인! 모델: {model or '(없음)'}" + (
                    f"  (받아 둔 모델: {', '.join(result[:6])})" if result else "\n받아 둔 모델이 없어요. 예: ollama pull llama3.2")
                short = "로컬 AI 연결 확인!"
            if pet:
                self.chat_post(pet, None, text, short, "데스크톱 펫 - AI")
            else:
                self.notify(text.replace("🤖 ", ""), "데스크톱 펫 - AI")
        net.Task("로컬 AI 확인", lambda stop: llm.models(url),
                 lambda task, result, why: self.tasks.put(lambda: (told(result, why), why or self.warm_llm(pet))))

    def warm_llm(self, pet=None):
        """로컬 AI 모델을 미리 GPU 메모리에 올려 둠 (켤 때·앱을 시작할 때). 이미 올라가 있으면 넘어감."""
        if not self.settings.get("llm_on") or getattr(self, "llm_warming", False):
            return
        url, model = self.settings.get("llm_url", ""), self.settings.get("llm_model", "")
        self.llm_warming = True

        def work(stop):
            name = llm.pick_model(url, model)
            if name in llm.loaded(url):
                return name, None
            return llm.warm(url, name)

        def done(result, why):
            self.llm_warming = False
            if why or not result or result[1] is None or result[1] < 3:
                return                                  # 실패는 물어볼 때 알려 줌, 금방 끝났으면 조용히
            text = f"🤖 로컬 AI 모델({result[0]})을 미리 올려 뒀어요 ({result[1]:.0f}초). 이제 빨리 대답해요."
            if pet:
                self.chat_post(pet, None, text, "로컬 AI 준비 끝!", "데스크톱 펫 - AI")
        net.Task("로컬 AI 준비", work, lambda task, result, why: self.tasks.put(lambda: done(result, why)))

    def chat_post(self, pet, worker, text, short, title):
        """뒤에서 하던 일의 결과를 그 대화에 적음 (대화 창이 닫혀 있으면 트레이로 알림)."""
        if pet not in self.pets:                      # 캐릭터가 바뀌었으면 같은 대화를 이어받은 펫에게
            pet = next((p for p in self.pets if p.chat_log is pet.chat_log), None)
        if not pet:
            self.notify(short, title)
            return
        who = worker if worker in self.pets else pet
        pet.chat_log.append((who.species, text))
        del pet.chat_log[:-200]
        who.say(short + " 결과는 대화 창에!", 90)
        w = self.chats.get(pet)
        if w and w.alive():
            w.refresh()
        else:
            self.notify(f"{short} {pet.species} 대화 창에서 볼 수 있어요.", title)

    # ----- 인터넷 (net.py)
    def start_net(self, label, work, finish, pet, worker, answer):
        """work 를 뒤에서 하고 finish(결과, 문제) 의 글을 대화에 적음. 반환: 바로 할 대답."""
        if self.net_task:
            return f"아직 {self.net_task.label} 중이에요. 끝나면 다시 말해 주세요."

        def done(task, result, why):                  # 작업 스레드 -> tk 스레드
            self.tasks.put(lambda: self.net_done(task, result, why, finish, pet, worker))
        self.net_task = net.Task(label, work, done)
        return answer

    def net_done(self, task, result, why, finish, pet, worker):
        if self.net_task is task:
            self.net_task = None
        stopped = task.stop.is_set()
        try:
            text = ("멈췄어요.\n" if stopped else "") + finish(result, why)
        except OSError as e:
            text, why = f"파일로 저장하지 못했어요: {e.strerror or e}", "save"
        self.chat_post(pet, worker, text, f"{task.label} " + ("멈췄어" if stopped else "실패했어" if why else "끝!"),
                       f"데스크톱 펫 - {task.label}")

    def stop_net(self):
        if self.net_task:
            self.net_task.stop.set()
        return bool(self.net_task)

    def open_crawl_folder(self):
        return os.path.isdir(net.CRAWL_DIR) and ex.launch(net.CRAWL_DIR)

    # ----- 화면 캡처 (capture.py)
    def start_capture(self, full=False, pet=None, worker=None):
        """펫과 우리 창을 잠깐 숨기고 화면을 찍음. 반환: 바로 할 대답."""
        if self.capturing:
            return "이미 캡처하는 중이에요."
        self.capturing = True
        cap.warm_ocr()                                # 글자 뽑기를 할지 몰라 OCR 엔진을 미리 올려 둠
        was_visible = self.visible
        if was_visible:
            self.set_visible(False)
        hidden = []
        for w in [*self.chats.values(), self.ui_windows.get("captures")]:
            try:
                if w and w.alive() and w.win.state() == "normal":
                    w.win.withdraw()
                    hidden.append(w)
            except tk.TclError:
                pass

        def restore():
            self.picker, self.capturing = None, False
            if was_visible:
                self.set_visible(True)
            for w in hidden:
                if w.alive():
                    w.win.deiconify()

        def done(img):
            restore()
            path = why = None
            try:
                path = cap.save_png(img) if img else None
            except OSError as e:
                why = f"캡처를 저장하지 못했어요: {e.strerror or e}"
            if path:
                self.open_window("captures").refresh(select=path)
            text = why or (f"캡처했어요! 'PDF로 만들어줘'나 '텍스트 추출'이라고 해 보세요.\n저장: {path}" if path
                           else "캡처를 취소했어요.")
            if pet:
                self.chat_post(pet, worker, text, "캡처 실패!" if why else "캡처 끝!" if path else "캡처 취소!", "데스크톱 펫 - 캡처")
            elif why:
                self.notify(why, "데스크톱 펫 - 캡처")

        def shoot():
            if self.closed:
                return
            try:
                shot, origin = cap.grab_screen()
                if full:
                    done(shot)
                else:
                    self.picker = cap.RegionPicker(self.root, shot, origin, done)
            except Exception as e:
                traceback.print_exc()
                restore()
                why = str(e) if isinstance(e, cap.CaptureError) else "화면을 캡처하지 못했어요."
                if pet:
                    self.chat_post(pet, worker, why, "캡처 실패!", "데스크톱 펫 - 캡처")
                else:
                    self.notify(why, "데스크톱 펫 - 캡처")
        self.root.update_idletasks()
        self.root.after(350, shoot)                   # 숨긴 창이 화면에서 사라질 시간
        return "화면 전체를 캡처할게요." if full else "캡처할 영역을 끌어서 골라 주세요. (Esc 취소)"

    def start_ocr(self, path, callback):
        """path 의 글자를 뒤에서 뽑아 callback(글자, 문제). 반환: 바로 할 대답."""
        if self.ocr_task:
            return "아직 다른 글자를 뽑는 중이에요. 끝나면 다시 말해 주세요."

        def finish(task, result, why):
            self.ocr_task = None
            callback(result, why)
        cap.warm_ocr()
        self.ocr_task = net.Task("텍스트 추출", lambda stop: cap.ocr(path),
                                 lambda task, result, why: self.tasks.put(lambda: finish(task, result, why)))
        return "글자를 뽑는 중이에요…"

    def open_capture_folder(self):
        return os.path.isdir(cap.DIR) and ex.launch(cap.DIR)

    def refresh_captures(self):
        w = self.ui_windows.get("captures")
        if w and w.alive():
            w.refresh()

    def after_program_change(self):
        self.tray.update_menu()
        w = self.ui_windows.get("programs")
        if w and w.alive():
            w.refresh()
