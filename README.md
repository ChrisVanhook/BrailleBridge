# Tactile Braille Display Simulator

A frontend-only React + Vite application that simulates a 20-cell tactile braille display window.

## Features

- 20 braille cells displayed in a paged window
- 6-dot braille layout per cell
- Text input for live translation
- Support for letters, spaces, common punctuation, capitals, and digits
- Responsive UI for desktop and mobile

## Setup

1. Install dependencies:

   ```bash
   npm install
   ```

2. Start the development server:

   ```bash
   npm run dev
   ```

3. Build for production:

   ```bash
   npm run build
   ```

4. Preview the production build locally:

   ```bash
   npm run preview
   ```

## Notes

- The simulator renders 20 translated braille cells at a time and pages through longer text with Previous/Next controls.
- Digits use a number sign followed by the corresponding braille letter pattern.
- Unsupported characters are shown as empty placeholder cells.
