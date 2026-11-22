/** Thrown for problems the user can fix (wrong password, email taken…). The message is shown as-is next to `field`. */
export class ValidationError extends Error {
  // Declared explicitly: `constructor(public field…)` (a "parameter property") is TypeScript-only syntax,
  // which this project disallows (erasableSyntaxOnly) so the code stays plain JavaScript once types are removed.
  field: string
  constructor(field: string, message: string) {
    super(message)
    this.name = 'ValidationError'
    this.field = field
  }
}
