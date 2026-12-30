* I want there to be a way from within the Dice Reader app to take a snapshot and manually label everything in the photo, it should be extremely simple to do so with just the keyboard. Right now there's an issue that any touch of the mouse or keyboard causes the camera to shake and we need to account for that. The app is also too complicated at the moment, I want it to be a much more simple UX.

* I want a skill for taking image(s) of real dice and creating blender versions of them using our existing systems. I want to match the font as close as possible, the inset of the text as much as possible, the colors, the bevels, textures, and patterns. This should not be perfect, it should be a good enough approximation so that we can produce synthetic data from these real images

* This entire project currently looks like an AI only project and is difficult to parse. There's too many gigantic Markdown files, things aren't named appropriately enough to describe what they do, code, file names, and file structure should speak for themselves where possible. Refactor the repository with the WRITING_GUIDE.md in mind. Also add a reference to the writing guide in the AGENTS.md

* is there anything in git that should be removed from git? we've updated the .gitignore after adding things to the repo.

* Make sure what's not included in the git repo is documented, and how to create or add those things are in the readme.