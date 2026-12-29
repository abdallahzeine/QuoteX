/** The description to show beside a product name: '' when it only repeats the name. */
export function productDescription(name: string, description: string): string {
  const text = description.trim()
  return text.toLocaleLowerCase() === name.trim().toLocaleLowerCase() ? '' : text
}
