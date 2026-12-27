import { type ReactNode, useId } from 'react'

interface SegmentedProps<T extends string | number | boolean> {
  label: string
  value: T
  options: [T, string][]
  onChange: (value: T) => void
}

/** A row of choices where one is on. */
export function Segmented<T extends string | number | boolean>(props: SegmentedProps<T>) {
  const name = useId()
  return (
    <div className="segmented" role="radiogroup" aria-label={props.label}>
      {props.options.map(([value, text]) => (
        <label key={text}>
          <input
            type="radio"
            name={name}
            checked={value === props.value}
            onChange={() => props.onChange(value)}
          />
          <span>{text}</span>
        </label>
      ))}
    </div>
  )
}

interface SettingProps {
  name: string
  about?: ReactNode
  children: ReactNode
}

/** One line of a settings list: what it is on the left, the control on the right. */
export function Setting({ name, about, children }: SettingProps) {
  return (
    <div className="setting">
      <div>
        <h3>{name}</h3>
        {about && <p>{about}</p>}
      </div>
      {children}
    </div>
  )
}

interface SwitchProps {
  label: string
  on: boolean
  onChange?: (on: boolean) => void // left out when it can't be changed
}

export function Switch({ label, on, onChange }: SwitchProps) {
  return (
    <span className="switch">
      <input
        type="checkbox"
        role="switch"
        aria-label={label}
        checked={on}
        disabled={!onChange}
        onChange={(event) => onChange?.(event.target.checked)}
      />
      <i />
    </span>
  )
}

interface SliderProps {
  label: string
  value: number
  min: number
  max: number
  step?: number
  onChange: (value: number) => void
}

export function Slider({ label, onChange, ...range }: SliderProps) {
  return (
    <>
      <output>{range.value}</output>
      <input
        className="wide"
        type="range"
        aria-label={label}
        {...range}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </>
  )
}
