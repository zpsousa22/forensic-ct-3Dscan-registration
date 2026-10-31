import tkinter as tk
from tkinter import messagebox, ttk
from auth import auth, INACTIVE
from UI.UI_theme import apply_theme

def login():

    def attempt_login():
        user_id = entry_user.get()
        password = entry_pass.get()

        result = auth(user_id, password)
        print("RESULTADO LOGIN:", result)

        # Password certa mas conta inativada pelo Admin: avisa e não entra.
        # Tem de vir antes do "if result:", porque o texto "inativo" conta como verdadeiro.
        if result == INACTIVE:
            messagebox.showerror("Conta inativa", "Esta conta está inativa. Contacta o administrador.")
            return

        if result:
            # login OK
            try:
                from UI.UI_menu import run_menu
                print("Import do menu OK")

                success_popup = tk.Toplevel(root)
                success_popup.title("Login")
                success_popup.resizable(False, False)
                success_popup.transient(root)
                success_popup.grab_set()

                tk.Label(
                    success_popup,
                    text="Login com sucesso!\nA entrar no menu...",
                    padx=20,
                    pady=15
                ).pack()

                def open_menu_after_delay():
                    if success_popup.winfo_exists():
                        success_popup.destroy()
                    root.destroy()
                    run_menu(result)

                success_popup.after(1500, open_menu_after_delay)
            except Exception as e:
                messagebox.showerror("Erro ao Abrir Menu", str(e))
                print("ERRO AO ABRIR MENU:", e)


        elif result == False:
            messagebox.showerror("Erro", "Credenciais inválidas")

        else:
            messagebox.showerror("Erro", "Erro no sistema")

    # janela
    root = tk.Tk()
    apply_theme(root)
    root.title("Login")
    root.geometry("320x260")

    container = ttk.Frame(root, padding=20)
    container.pack(fill="both", expand=True)

    ttk.Label(container, text="ID de Utilizador").pack(pady=5)
    entry_user = ttk.Entry(container)
    entry_user.pack(pady=5)

    ttk.Label(container, text="Password").pack(pady=5)
    entry_pass = ttk.Entry(container, show="*")
    entry_pass.pack(pady=5)

    def demo_login_admin():
        entry_user.delete(0, tk.END)
        entry_user.insert(0, "1")
        entry_pass.delete(0, tk.END)
        entry_pass.insert(0, "Admin12345")
        attempt_login()

    def demo_login_consultor():
        entry_user.delete(0, tk.END)
        entry_user.insert(0, "8")
        entry_pass.delete(0, tk.END)
        entry_pass.insert(0, "Consultor123")
        attempt_login()

    def demo_login_tecnico():
        entry_user.delete(0, tk.END)
        entry_user.insert(0, "9")
        entry_pass.delete(0, tk.END)
        entry_pass.insert(0, "Tecnico123")
        attempt_login()

    # botões
    ttk.Button(container, text="Login", command=attempt_login).pack(pady=(15, 5), fill="x")

    demo_frame = ttk.Frame(container)
    demo_frame.pack(pady=5)

    ttk.Button(demo_frame, text="Login Admin", command=demo_login_admin).pack(side="left", padx=3)
    ttk.Button(demo_frame, text="Login Consultor", command=demo_login_consultor).pack(side="left", padx=3)
    ttk.Button(demo_frame, text="Login Técnico", command=demo_login_tecnico).pack(side="left", padx=3)

    root.mainloop()