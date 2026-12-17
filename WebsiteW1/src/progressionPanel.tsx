import { useState } from "react";
import { previewPlan, fromBeeMilestones, type PlanPreview, type PlanError, type GoalPreview } from "./progressionPlan";
import { GuidedGoalEditor } from "./progressionGoalForm";
import { t } from "./ui";
import "./progressionPanel.css";

function example() {
  return JSON.stringify({
    schema: "kk.progress-plan/1", targets: ["finish"],
    resources: [{id:"ticket",label:t("Билеты","Tickets"),available:"8"}, {id:"glue",label:t("Клей","Glue"),available:null}],
    goals: [{id:"prep",title:t("Подготовить запас","Prepare supplies"),spend:{ticket:"5"}},
      {id:"finish",title:t("Проверить итог","Review the result"),after:["prep"],spend:{ticket:"6",glue:null}}],
  }, null, 2);
}
function errorText(e: PlanError) {
  switch (e.code) {
    case "id": return t("Начните ID со строчной латинской буквы. Допускаются буквы, цифры, дефис и _.","Start the ID with a lowercase ASCII letter; use lowercase letters, digits, a hyphen or _.");
    case "label": return t("Укажите название длиной до 96 символов.","Enter a title up to 96 characters.");
    case "cycle": return t("Есть цикл зависимостей. Уберите ссылку, которая ведёт к предыдущей цели.","A dependency cycle leads back to an earlier goal. Remove that link.");
    case "outside_targets": return t("Эта цель не ведёт ни к одному из выбранных targets.","This goal does not lead to any selected target.");
    case "unknown_dependency": case "targets": return t("Проверьте ссылки: выбранные цели и их предшественники должны существовать.","Check references: targets and prerequisites must exist.");
    case "done_dependency": return t("Предшественник завершённой цели не отмечен как выполненный.","A completed goal has an unfinished prerequisite.");
    case "undeclared_resource": return t("Сначала объявите ресурс в списке resources.","Declare this resource in resources before referencing it.");
    case "quantity": return t('Для количества используйте строку из 1–30 цифр без лишних нулей или null для неизвестного.', 'Use a 1–30 digit string without extra leading zeros, or null for unknown.');
    case "version": return t("Поддерживается только версия kk.progress-plan/1.","Only kk.progress-plan/1 is supported.");
    case "duplicate_key": case "duplicate_goal": case "duplicate_reference": case "duplicate_resource":
      return t("Повторяется ключ, ID или ссылка. Оставьте одно значение.","A key, ID or reference is duplicated. Keep only one value.");
    case "native_size": case "native_shape": case "native_milestone_only":
      return t("Разрешены только 1–128 простых вех Bees с целым Data от 1 до 50. Другие операции не переносятся.","Only 1–128 plain Bees milestones with integer Data from 1 to 50 can be converted. Other operations are not transferred.");
    case "size": case "complexity": case "container_size": case "goals": case "resources": case "edges":
      return t("План превышает лимит размера или сложности. Разделите его на независимые части.","The plan exceeds a size or complexity limit. Split it into smaller independent plans.");
    case "json": return t("Проверьте синтаксис JSON. Количества ресурсов записываются строками.","Check the JSON syntax. Resource quantities are written as strings.");
    default: return t("Проверьте структуру поля по образцу: неизвестные и недопустимые поля не принимаются.","Check the field against the example; unknown or invalid fields are not accepted.");
  }
}
function status(s: GoalPreview["status"]) {
  switch(s) {
    case "done": return t("Отмечено вручную","Manually completed");
    case "dependencies": return t("Ожидает предшественников","Waiting for prerequisites");
    case "short": return t("Недостаточно ресурсов","Insufficient resources");
    case "unknown": return t("Не хватает данных","Missing information");
    case "reviewable": return t("Можно рассмотреть отдельно","Individually feasible");
  }
}

export function ProgressionPreviewPanel() {
  const [raw,setRaw]=useState(""), [result,setResult]=useState<PlanPreview|null>(null);
  const [converted,setConverted]=useState(false);
  const change=(x:string)=>{setRaw(x);setResult(null);setConverted(false);};
  const parse=()=>{setConverted(false);setResult(previewPlan(raw));};
  const convert=()=>{
    const r=fromBeeMilestones(raw);
    setConverted(r.ok);setResult(r.ok?previewPlan(r.json):r);
  };
  const n=(v:string|null)=>v===null?t("Неизвестно","Unknown"):BigInt(v).toLocaleString(t("ru","en"));
  return <div className="progression-preview">
    <div className="line spread heading"><h1>{t("План развития","Progression plan")}</h1></div>
    <p>{t("Ручной черновик в этой вкладке. Он не читает игровой профиль, ничего не запускает и не сохраняет.",
      "A manual draft in this tab. It does not read a game profile, run actions, or save your input.")}</p>
    <div className="split"><section>
      <h2>{t("Исходный план","Plan input")}</h2>
      <label htmlFor="kp-plan">{t("JSON плана","Plan JSON")}</label>
      <textarea id="kp-plan" rows={10} value={raw} onChange={e=>change(e.currentTarget.value)}
        spellCheck={false} maxLength={65536} aria-describedby="kp-help" />
      <p id="kp-help">{t('Вводите ресурсы строками ("0" — известный ноль, null — неизвестно). До 128 целей. Изменения очищают старый результат.',
        'Enter resources as strings ("0" is known zero; null is unknown). Up to 128 goals. Editing clears the old preview.')}</p>
      <div className="line wrap"><button type="button" disabled={!raw.trim()} onClick={parse}>{t("Проверить план","Preview plan")}</button>
        <button type="button" disabled={!!raw} onClick={()=>change(example())}>{t("Загрузить пример","Load an example")}</button></div>
      <GuidedGoalEditor key={raw} source={raw} errorText={errorText} commit={next=>{
        change(next);setResult(previewPlan(next));
        requestAnimationFrame(()=>document.getElementById("kp-form-toggle")?.focus());
      }}/>
      <details><summary>{t("Импорт числовых вех Bees","Import numeric Bees milestones")}</summary>
        <p>{t("Вставьте массив простых шагов Bees без опций. Кнопка преобразует их только в условия ручной проверки. Исходный текст не меняется.",
          "Paste plain Bees steps with no options. Convert creates manual checks only; it does not replace your source text.")}</p>
        <button type="button" disabled={!raw.trim()} onClick={convert}>{t("Преобразовать в ручной план","Convert to manual plan")}</button>
      </details>
    </section><section aria-labelledby="kp-result"><h2 id="kp-result">{t("Предпросмотр","Preview")}</h2>
      {!result?<p>{t("Вставьте план или загрузите пример, затем нажмите «Проверить план».","Paste a plan or load an example, then choose Preview plan.")}</p>:
       !result.ok?<p role="alert">{errorText(result)} <code>{result.code}{result.at?" · "+result.at:""}</code></p>:
       <>
        <p role="status">{converted?t("Получен ручной план, не игровой маршрут.","Converted to a manual plan, not a game route."):t("План проверен.","Plan validated.")} {t("Целей","Goals")}: {result.goals.length}.</p>
        <h3>{t("Расходы по всем незавершённым целям","Spending across unfinished goals")}</h3>
        {!result.resources.length?<p>{t("Ресурсы не объявлены.","No resources declared.")}</p>:
          <dl className="kp-budget">{result.resources.map(r=><div key={r.id}>
            <dt>{r.label}</dt><dd>{t("В наличии","Available")}: {n(r.available)} · {t("Всего нужно","Required")}: {n(r.total)}
              {r.total===null&&<> ({t("известно не меньше","known minimum")} {n(r.knownSubtotal)})</>}
              <br/>{t("Не хватает","Shortage")}: {n(r.shortage)}
              {r.shortage===null&&r.shortageLowerBound!==null&&<> ({t("не меньше","at least")} {n(r.shortageLowerBound)})</>}</dd>
          </div>)}</dl>}
        <h3>{t("Цели по зависимостям","Goals in dependency order")}</h3>
        <p>{t("Доступность каждой цели оценивается отдельно. Две доступные цели могут делить один запас.","Each goal is evaluated individually. Two feasible goals may share the same stock.")}</p>
        <ol className="kp-goals">{result.goals.map(g=><li key={g.id}><b>{g.title}</b> <code>{g.id}</code><br/>{status(g.status)}
          {g.waitingFor.length>0&&<> · {g.waitingFor.join(", ")}</>}
          {g.short.length>0&&<div>{t("Нехватка","Short")}: {g.short.join(", ")}</div>}
          {g.unknown.length>0&&<div>{t("Нет данных","Unknown")}: {g.unknown.join(", ")}</div>}</li>)}</ol>
        <details><summary>{t("JSON ручного плана","Manual plan JSON")}</summary>
          <label htmlFor="kp-export">{t("Для ручного копирования","For manual copying")}</label>
          <textarea id="kp-export" readOnly rows={5} value={result.json}/></details>
       </>}
    </section></div>
  </div>;
}
