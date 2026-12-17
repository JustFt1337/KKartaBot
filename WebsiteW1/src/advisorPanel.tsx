import { bees } from "../generated/rules";
import { t } from "./ui";
import { auditBlueDraft,ruleBase,ruleRevision } from "./advisorSources";

export function AdvisorSources({cells}:{cells:readonly {type:number}[]}) {
  const audit=auditBlueDraft(cells,bees);
  return <>
    <h2>{t("Источники по составу","Composition sources")}</h2>
    <p>{t("Стратегия и стадия улья не определяются по внешнему виду. Ниже можно отдельно открыть справочную модель для синего улья после Pop Star.", "Hive strategy and stage are not inferred from appearance. The optional reference below describes a post-Pop Star blue-hive model.")}</p>
    <details className="advisor-rules">
      <summary>{t("Показать расчёт BSS Optimizer · Blue","Show BSS Optimizer breakdown · Blue")}</summary>
      <p>{t("Слева — число пчёл указанных видов в вашем ручном черновике. Единицы правила — отдельный счётчик сообщества: некоторые виды учитываются лишь раз. Это не число активных баффов.", "Bee counts refer to the named species in your manual draft. Rule units are a separate community convention: certain species count only once. They are not active buffs.")}</p>
      {!audit ? <p>{t("Неполный черновик или неизвестный каталог. Расчёт недоступен.","Incomplete draft or unknown catalog; no counts available.")}</p> :
        audit.map(({rule,contributors,bees:total,units})=><div key={rule.key} data-rule={rule.key} className="ingredient">
          <h3>{rule.name}</h3>
          <p>{t("Пчёл в черновике: ","Bees in draft: ")}<b data-total="bees">{total}</b>{" · "}
            {t("единиц правила: ","rule units: ")}<b data-total="units">{units}</b></p>
          <ul>{contributors.map(({bee,bees:count,units:weight,weight:mode})=><li key={bee}>
            {bee} Bee × {count} → {weight} ({mode==="each"?t("каждая пчела","per bee"):t("наличие вида","species present")})
          </li>)}</ul>
          <a href={ruleBase+"#"+rule.lines} target="_blank" rel="noopener noreferrer">{t("Исходник правила","Rule source")} · {ruleRevision.slice(0,7)}</a>
        </div>)}
      <p>{t("Beequips и игровые наблюдения не учитываются. Частота токенов, реальный uptime и рекомендации для Red, White или Mixed из этих чисел не следуют.", "Beequips and live observations are excluded. These counts do not establish token frequency, actual uptime, or recommendations for red, white or mixed hives.")}</p>
    </details>
  </>;
}
