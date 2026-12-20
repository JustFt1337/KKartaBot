import { useEffect, useState } from "react";
import { api } from "./api";
import { t } from "./ui";

type Item = { id: string; label: string; revision: string; bytes: number };
type Listing = { items: Item[] };

function minify(source: string): Promise<string> {
  const worker = new Worker("/w1/lua-worker.js");
  return new Promise<string>((resolve, reject) => {
    const fail = () => reject(new Error(t(
      "Не удалось обработать Lua. Файл не отправлен.",
      "Lua processing failed. Nothing uploaded.")));
    const timer = setTimeout(fail, 15000);
    worker.onerror = () => { clearTimeout(timer); fail(); };
    worker.onmessage = ({ data }) => {
      clearTimeout(timer);
      if (typeof data === "string" && data.length) resolve(data);
      else fail();
    };
    worker.postMessage(source);
  }).finally(() => worker.terminate());
}

export function Releases() {
  const [items, setItems] = useState<Item[]>([]);
  const [editing, edit] = useState<Item>();
  const [remove, setRemove] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, status] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    api<Listing>("scripts/list", {}, controller.signal)
      .then(data => { if (!controller.signal.aborted) setItems(data.items); })
      .catch(() => { if (!controller.signal.aborted) status(t("Ошибка загрузки", "Could not load releases")); });
    return () => controller.abort();
  }, []);

  function select(item?: Item, deleting = false) {
    edit(item);
    setRemove(deleting);
    status("");
  }
  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      status(t("Скопировано", "Copied"));
    } catch { status(t("Скопируйте текст из поля вручную", "Copy the field manually")); }
  }
  return <details className="card">
    <summary>{t("Скрипты Lua", "Lua scripts")} · {items.length}</summary>
    <p>{t("Любой со ссылкой может сохранить сборку. Загружайте только публичный файл без секретов. До 2 МиБ.",
      "Anyone with the link can save the build. Upload only public files without secrets. Up to 2 MiB.")}</p>
    {items.map(item => {
      const url = location.origin + "/kk/releases/" + item.id + ".lua";
      const command = 'loadstring(game:HttpGet("' + url + '"))()';
      return <fieldset key={item.id}>
        <legend>{item.label} · {Math.ceil(item.bytes / 1024)} KiB</legend>
        <input readOnly aria-label="URL" value={url} onFocus={e => e.target.select()} />
        <button type="button" onClick={() => copy(url)}>{t("Копировать ссылку", "Copy link")}</button>
        <input readOnly aria-label="loadstring" value={command} onFocus={e => e.target.select()} />
        <button type="button" onClick={() => copy(command)}>{t("Копировать loadstring", "Copy loadstring")}</button>
        <button type="button" disabled={busy} onClick={() => select(item)}>{t("Обновить", "Update")}</button>
        <button type="button" disabled={busy} onClick={() => select(item, true)}>{t("Удалить", "Delete")}</button>
      </fieldset>;
    })}
    <p role="status">{message}</p>
    <form key={String(remove) + editing?.id} onSubmit={async e => {
      e.preventDefault();
      if (busy) return;
      const form = e.currentTarget;
      const data = new FormData(form);
      const file = data.get("file");
      if (!remove && (!(file instanceof File) || !/\.lua(u)?$/i.test(file.name)
        || !file.size || file.size > 2097152)) {
        status(t("Выберите .lua или .luau до 2 МиБ", "Choose .lua or .luau up to 2 MiB"));
        return;
      }
      setBusy(true);
      try {
        let release = !remove && file instanceof File
          ? new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer()) : undefined;
        if (release !== undefined && data.has("minify")) {
          status(t("Обработка в браузере…", "Processing locally…"));
          release = await minify(release);
        }
        const result = await api<Listing>("scripts/write", {
          action: remove ? "delete" : editing ? "replace" : "create",
          id: editing?.id, revision: editing?.revision, label: data.get("label"),
          password: data.get("password"), otp: data.get("otp"), confirm: true, release,
        });
        setItems(result.items);
        form.reset();
        select();
        status(remove ? t("Ссылка отключена", "Link disabled") : t("Опубликовано", "Published"));
      } catch (error) {
        status(t("Проверьте файл, пароль и TOTP. При конфликте обновите страницу.",
          "Check file, password and TOTP. Refresh on conflict.") + " " + (error instanceof Error ? error.message : ""));
      } finally { setBusy(false); }
    }}>
      <fieldset disabled={busy}>
        <legend>{remove ? t("Удалить сборку и отключить ссылку", "Delete build and disable link")
          : editing ? t("Заменить по прежней ссылке", "Replace at same URL") : t("Новая сборка", "New build")} {editing?.label}</legend>
        {!remove && <>
          <label>{t("Название", "Name")}<input name="label" required maxLength={80} defaultValue={editing?.label} /></label>
          <label><input type="checkbox" name="minify" defaultChecked />{t(
            "Минификация в браузере · переименовать локальные переменные и функции, убрать комментарии. Строки и логика останутся читаемыми.",
            "Minify locally · rename locals and functions, remove comments. Strings and logic stay readable.")}</label>
          <label>{t("Файл Lua / Luau", "Lua / Luau file")}<input name="file" type="file" required accept=".lua,.luau" /></label>
        </>}
        <label>{t("Пароль", "Password")}<input name="password" type="password" required autoComplete="current-password" /></label>
        <label>TOTP<input name="otp" required pattern="[0-9]{6}" inputMode="numeric" autoComplete="one-time-code" /></label>
        <label><input type="checkbox" required />{remove ? t("Подтверждаю удаление", "Confirm deletion")
          : t("Разрешаю скачивание всем по ссылке", "Allow anyone with the link to download")}</label>
        <button type="submit">{remove ? t("Удалить", "Delete") : t("Опубликовать", "Publish")}</button>
        {editing && <button type="button" onClick={() => select()}>{t("Отмена", "Cancel")}</button>}
      </fieldset>
    </form>
  </details>;
}
