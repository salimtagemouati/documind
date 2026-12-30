import type { Organization } from '../../types'

interface Props {
  organization: Organization
  value: string
  onChange: (organizationId: string) => void
}

/** Where the next upload goes. Personal is the default, so nothing is filed with an organization by accident. */
export default function UploadTarget({ organization, value, onChange }: Props) {
  const options = [
    { id: '', name: 'Personal', about: 'Only you can see it.' },
    { id: organization.id, name: organization.name, about: 'Only you, until you share it.' },
  ]
  return <fieldset className="upload-target">
    <legend>Add the next file to</legend>
    {options.map(option => <label key={option.id}>
      <input type="radio" name="upload-target" checked={value === option.id} onChange={() => onChange(option.id)} />
      <span>{option.name}<small>{option.about}</small></span>
    </label>)}
  </fieldset>
}
