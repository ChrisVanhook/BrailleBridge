# Tactile Braille Display Simulator

A frontend-only React + Vite application that simulates an 8-cell tactile braille display.

## Features

- 8 braille cells displayed horizontally on larger screens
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

- The simulator renders the first 8 translated braille cells at a time.
- Digits use a number sign followed by the corresponding braille letter pattern.
- Unsupported characters are shown as empty placeholder cells.
