# Video script: Book Vault (about 5–6 minutes)

One screen recording with your own voice, in English. **Do** is what you click, **Say** is what
you say. Change any sentence so it sounds like you. Accent and editing are not graded, and a
short pause while a page loads is fine.

| # | Part | Where | About | Course requirement |
|---|---|---|---|---|
| 1 | Hello | bookvault.me | 0:30 | Purpose |
| 2 | How it is built | README diagram | 0:45 | Architecture |
| 3 | Add a book | bookvault.me | 1:20 | Working product |
| 4 | Ask in plain English | bookvault.me | 1:10 | AI, real model |
| 5 | Saved data | local copy | 0:40 | Persistence |
| 6 | Something breaks | local copy | 0:45 | Failure and recovery |
| 7 | Proof and limits | GitHub | 0:50 | Verification |

## Before you record

1. **Start the local copy** (parts 5 and 6). It is separate from your other data, needs no AI key,
   and uses the offline test model. In a terminal, in the project folder:

   ```bash
   export COMPOSE_PROJECT_NAME=bvvideo FRONTEND_PORT=8090 AI_MODEL=fake DEMO_PASSWORD=video-demo-1234
   ```

   ```bash
   docker compose up --build -d --wait
   ```

   Then type `clear`. Use this same terminal window while recording.
2. **Open these browser tabs**, in this order:
   1. <https://bookvault.me>, logged in as `demo`
   2. the architecture diagram in the README on GitHub
   3. <http://localhost:8090>, logged in as `demo` (password `video-demo-1234`)
   4. the newest green run on the GitHub **Actions** page
   5. `eval/results.md` on GitHub, at the **Results** table
3. **Use only the `demo` account.** Don't open **People** or **Requests** on bookvault.me: real
   users could appear. Never show a password, an API key or a `.env` file.
4. Turn off notifications and make the text bigger (browser zoom 125%).
5. **Practice once with a timer.** Do the clicks too, then delete the practice book from part 3.

## 1. Hello

**Do:** show the book list on bookvault.me.

**Say:**

> Hi, I'm Gal, and this is Book Vault. I love reading, and I wanted one place for all my books:
> what I own, what I've read, and what I thought about it. My favourite part is that I get to stay
> organized with my book collection. The site is live at bookvault.me. I'm using a demo account
> with sample data.

## 2. How it is built

**Do:** show the diagram. Move the mouse from box to box as you talk.

**Say:**

> The project has three services. The frontend is a React app. It only talks to the backend, which
> is built with FastAPI. The backend is the only one that owns the database, so all the rules about
> who can see what are in one place. The third service is the AI service, built with Pydantic AI.
> The browser never calls it. The backend does. Everything runs together with Docker Compose. I
> built it with the help of Claude Code. It wrote most of the code, and I chose the idea, the
> features and the design, and tested the site myself.

## 3. Add a book

**Do:**
1. On bookvault.me, press **Add book**. Title `חולית`, author `פרנק הרברט`, genre Sci-Fi.
2. Choose **Part of a series** and press **Add book**, so the error shows.
3. Series name `חולית`. Press **Add book** again.
4. Choose **Sci-Fi** in the Genre filter, so both Dune books are close together. *Dune* in English
   is already in the demo account. Wait for the Hebrew cover, then point at `חולית` and at *Dune*.
5. Choose **Stand-alone books** in the Series filter, then clear the filters.

**Say:**

> Let's add a book. This is Dune, in Hebrew. I say it's part of a series, but I forget the name.
> The form tells me what's missing, and the backend checks the same rule again. Now I add the name
> and save.
>
> The backend looks for a cover in the language of the title. For example, this is the same book
> twice. Here the title is in Hebrew, "חולית", so I see the Hebrew cover. And here the title is
> "Dune", so I see the English cover. If it can't find one, I can upload my own picture. And I can
> filter my books, for example to see only stand-alone books.

## 4. Ask in plain English

**Do:**
1. Open **Ask** and type `unread fantasy with found family`.
2. Point at the filters it shows, then at the book.
3. Type `slow-burn romances I haven't started`.

**Say:**

> This is the AI part, and here it uses a real model, Claude Haiku. I ask in normal English:
> unread fantasy with found family.
>
> The AI doesn't write a free answer. It must return a search plan: a genre, read or unread, a
> rating, a trope, a series. Pydantic checks that plan. Then the backend checks it again, and loads the books
> from its own database. So the AI can't invent a book, and it can't show me another person's
> books.
>
> Here I write "slow-burn" with a line in the middle, and it still finds my "slow burn" trope. The
> AI has tools that read the lists of my own tropes and series.

## 5. Saved data

**Do:**
1. Go to the local tab. Open *Legends & Lattes* and press **Mark as read**.
2. In the terminal: `docker compose restart backend`
3. Wait a few seconds, then refresh the page. It still says **Read**.

**Say:**

> Now I'm on my own computer, with the same project in Docker. I mark this book as read. Then I
> restart the backend. I refresh the page, and the book is still marked as read, and I'm still
> logged in. The data is saved in the database, in a Docker volume, and not just on the screen.

## 6. Something breaks

**Do:**
1. In the terminal: `docker compose stop ai-service`
2. Open **Ask** and type `unread fantasy`. The error shows. Open **Books**: the list still works.
3. In the terminal: `docker compose up -d --wait` (about 10 seconds)
4. Ask the same question again. It works.

**Say:**

> What happens when something breaks? I stop the AI service and ask a question. I get a clear
> message: the AI is unavailable, try again or use the filters. The rest of the site still works.
>
> Now I start it again, and the search is back. This local copy uses a simple test model and not
> the real AI, so I can test without a key and without paying.

## 7. Proof and limits

**Do:**
1. Show the green run on GitHub Actions, and point at the commit number.
2. Show the Results table in `eval/results.md`, and point at 100% and the date.
3. Go back to bookvault.me.

**Say:**

> This is the exact version I'm showing, and all the automatic checks are green. They run the tests
> for all three services, and a test of the whole system in Docker.
>
> The AI is measured too, with thirty questions. On December 30th, Claude Haiku found the right
> books for all of them. A simple keyword search got 80 percent.
>
> It's not perfect. One limitation is that the AI search can only filter my books. It can't
> answer a question like "what should I read next?". That would be my next step. Thank you for watching!

## After recording

- Delete the practice book from the demo account on bookvault.me.
- Remove the local copy. `-p bvvideo` matters: without it, your other local data could be deleted.

  ```bash
  docker compose -p bvvideo down -v
  ```

- Watch the whole video once. Is there a password, a key or another person's name in it?
- Upload it as **unlisted**, open the link in a private window to check that it works without
  logging in, and add it to the README and to the EX3 submission.

## Hard words

| Word | Say it like |
|---|---|
| Pydantic | pie-DAN-tik |
| trope | trohp (one syllable) |
| Haiku | HIGH-koo |
| genre | ZHAHN-ruh |
| unavailable | un-uh-VAY-luh-bul |
