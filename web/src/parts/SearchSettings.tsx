import { useApp } from '../logic/app'
import { Segmented, Setting, Slider, Switch } from './Controls'

/** The four settings that change which passages the model reads. */
export function SearchSettings() {
  const { settings, change } = useApp()
  return (
    <>
      <Setting
        name="Search by"
        about="Meaning finds different wording. Keyword finds exact names and figures."
      >
        <Segmented
          label="Search by"
          value={settings.search_by}
          options={[
            ['both', 'Both'],
            ['meaning', 'Meaning'],
            ['keyword', 'Keyword'],
          ]}
          onChange={(search_by) => change({ search_by })}
        />
      </Setting>
      <Setting
        name="Passages from each search"
        about="More gives the ranking step more to choose from, but takes longer."
      >
        <Slider
          label="Passages from each search"
          min={10}
          max={50}
          step={5}
          value={settings.candidates}
          onChange={(candidates) => change({ candidates })}
        />
      </Setting>
      <Setting
        name="Rank them again"
        about="A second model scores each passage against your question."
      >
        <Switch
          label="Rank them again"
          on={settings.rerank}
          onChange={(rerank) => change({ rerank })}
        />
      </Setting>
      <Setting
        name="Passages the model reads"
        about="Too few can miss the answer. Too many slow it down."
      >
        <Slider
          label="Passages the model reads"
          min={1}
          max={12}
          value={settings.passages_read}
          onChange={(passages_read) => change({ passages_read })}
        />
      </Setting>
    </>
  )
}
