import { useTranslation } from "react-i18next";
import { joinedParts, monthName, type Cohort } from "./cohort";

// Always on screen: whose rules the answers are for.
export function CohortChip({ cohort }: { cohort: Cohort }) {
  const { t, i18n } = useTranslation();
  const parts = [cohort.program, cohort.mode && t(`mode.${cohort.mode}`)];
  if (cohort.joined) {
    const { year, month } = joinedParts(cohort.joined);
    parts.push(`${monthName(month, i18n.language)} ${year}`);
  }
  const known = parts.filter(Boolean).join(" · ");
  return (
    <span className="chip" data-testid="cohort">
      {known || t("cohort.notSet")}
    </span>
  );
}
