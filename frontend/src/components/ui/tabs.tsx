import * as T from "@radix-ui/react-tabs";
import type { ReactNode } from "react";

export function Tabs({ tabs, value, onChange }: { tabs: { id: string; label: string; content: ReactNode }[]; value?: string; onChange?: (v: string) => void }) {
  return (
    <T.Root defaultValue={tabs[0].id} value={value} onValueChange={onChange}>
      <T.List className="mb-4 flex gap-1 overflow-x-auto border-b border-ink-200" aria-label="Sections">
        {tabs.map((t) => (
          <T.Trigger key={t.id} value={t.id}
            className="-mb-px whitespace-nowrap border-b-2 border-transparent px-3 py-2 text-sm font-medium text-ink-500 hover:text-ink-800 data-[state=active]:border-brand-600 data-[state=active]:text-brand-700">
            {t.label}
          </T.Trigger>
        ))}
      </T.List>
      {tabs.map((t) => <T.Content key={t.id} value={t.id} className="focus:outline-none">{t.content}</T.Content>)}
    </T.Root>
  );
}
