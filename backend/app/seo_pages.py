"""Keyword landing pages ("one page per service") for organic search.

Modeled on a plain local-SEO playbook, translated to a SaaS product:

1. One page per search term, each at its own URL (PAGES below).
2. <title> is the search term, said plainly.
3. The <h1> matches the title.
4. 500+ words per page that answer what people actually ask (each page ends in
   an FAQ, mirrored as FAQPage JSON-LD). tests/test_seo_pages.py enforces the
   word floor so a later edit can't quietly thin a page out.
5. Pages link to each other. In local SEO that's services <-> cities; here it's
   topic pages (what Tacit is) <-> platform pages (where you post: LinkedIn, X,
   Substack). Every topic page links every platform page and vice versa, plus a
   /guides hub that links everything.

Steps 6 and 7 (a fully filled-out business profile, asking for reviews) happen
off-site; see docs/seo-playbook.md.

Copy rule: only describe what the product actually does today. Tacit has no
direct posting to LinkedIn/X/Substack -- it has a Copy button, a .md export, a
Share menu with network share intents, public share pages, and a chat that can
draft from your saved sources. The pages say exactly that, and say what it
doesn't do. Same reason browser-extension/STORE_LISTING.md pulled the old
"publish on social media" line.

Content strings are trusted, hand-written HTML (they may contain <a> tags);
nothing here comes from users.
"""

import html
import json

SITE = "https://www.trytacit.app"
CHROME_EXTENSION_URL = "https://chromewebstore.google.com/detail/save-to-tacit/ipmhnnngmpnafgemmbihpiifpkenpffj"

# kind: "topic" pages are the search terms; "platform" pages are the
# where-you-post pages they cross-link with.
PAGES = [
    {
        "slug": "second-brain-app",
        "kind": "topic",
        "nav": "Second brain app",
        "h1": "Second Brain App for Everything You Read and Watch",
        "description": "Tacit is a second brain app that saves YouTube videos, articles, tweets, and PDFs, summarizes them, links related ideas, and lets you ask questions across all of it.",
        "intro": [
            "Most second brain systems fail the same way. You set up the folders, you pick a tagging scheme, you feel organized for about two weeks, and then you stop doing the filing because the filing is the work. The notes pile up in an inbox you never open again.",
            "Tacit is a second brain app built around one bet: if saving something takes more than one step, you won't do it, and if finding it later depends on how you filed it, you won't find it. So you drop a link, and Tacit does the rest.",
        ],
        "sections": [
            ("What happens when you save something", [
                "Paste a URL into Tacit. It can be a YouTube video, a TikTok, an Instagram reel, a tweet or X thread, a blog post, a PDF, or almost any webpage. Tacit pulls the content in. For video and audio it gets the transcript, and if there isn't one, it transcribes the audio itself. Then it writes a short summary, pulls out key points, picks a category, and adds tags.",
                "The item lands as a card on an infinite canvas. Tacit compares it to everything else you've saved and draws a line to the cards that are about the same thing. You didn't make that connection. It found it by meaning, not by matching tags you typed.",
            ]),
            ("Asking your second brain a question", [
                "This is the part I care about most. A second brain you can't talk to is just a nicer bookmarks folder. In Tacit you type a question into the chat, like \"what did that podcast say about pricing?\" or \"what have I saved about sleep this month?\", and it searches your canvas by meaning and answers with citations to the exact cards it used.",
                "If the answer isn't in what you saved, it can search the web, and it tells you which parts came from where. It also remembers people. Mention a colleague or an author in chat and Tacit keeps a short profile, so the next time they come up, it already has context.",
            ]),
            ("Why a canvas instead of folders", [
                "Folders force you to decide where something belongs at the moment you know the least about it. A canvas doesn't. Cards cluster by topic on their own, you can drag them around, and one click auto-arranges everything by category. Click a category in the sidebar and everything else dims.",
                "Honestly, some people prefer a list. If you do, search works from anywhere: type and the canvas filters live by title, tag, or full text.",
            ]),
            ("Getting things in from anywhere", [
                "Tacit runs in the browser and installs as a PWA on your phone. There's an iOS Shortcut so you can share a link from Safari or any app straight onto your canvas, and a <a href=\"" + CHROME_EXTENSION_URL + "\">Chrome extension</a> that saves the page you're looking at, including pages you need to be logged in to see.",
            ]),
        ],
        "faqs": [
            ("What is a second brain app?", "A second brain app is a place outside your head where you keep what you learn, so you can find and reuse it later. The good ones make saving fast and finding easy. Tacit does both by summarizing every item you save and letting you search and ask questions in plain language."),
            ("Do I need to organize or tag anything?", "No. Tacit writes the summary, category, and tags for you, and links related items automatically. You can still add your own notes and drag cards around if you want to."),
            ("Can it handle video?", "Yes. YouTube videos come in with full transcripts. TikTok and Instagram videos get their audio transcribed. You can search inside what was said, not just the title."),
            ("Is my saved content public?", "No. Everything you save is private to your account. A card only appears on Tacit's public landing page if you switch on \"Add to landing page\" for that specific card."),
        ],
    },
    {
        "slug": "knowledge-management",
        "kind": "topic",
        "nav": "Knowledge management",
        "h1": "Personal Knowledge Management Tool That Organizes Itself",
        "description": "Tacit is a personal knowledge management tool: save links, videos, and PDFs, get automatic summaries and connections, and search or chat with your whole library.",
        "intro": [
            "Personal knowledge management sounds like a discipline, and that's the problem. The methods are fine. Capture, organize, distill, express. But almost everyone stalls at step two, because organizing by hand is slow and boring and never finished.",
            "Tacit is a personal knowledge management tool that takes the organizing step off your plate. You capture. It sorts, summarizes, and connects. You spend your time on the two steps that actually matter: thinking about what you learned and doing something with it.",
        ],
        "sections": [
            ("Capture: one step, from anywhere", [
                "Drop a URL into the bar at the top of your canvas. Tacit supports YouTube, TikTok, Instagram, articles, tweets and X threads, PDFs, and most other webpages. You can also upload documents and write your own notes as cards. On your phone, share a link to the iOS Shortcut. On desktop, use the <a href=\"" + CHROME_EXTENSION_URL + "\">Save to Tacit extension</a>.",
                "If you save the same link twice, Tacit notices, skips the duplicate, and scrolls you to the card you already have.",
            ]),
            ("Organize: done for you", [
                "Every item gets a title, a two or three sentence summary, a category, tags, and the people and companies it mentions. Then Tacit computes how close it is in meaning to everything else you've saved and draws edges between related cards. That's the knowledge graph most PKM people spend weekends building by hand with backlinks.",
                "You can still steer it. Ask the chat to link two cards, or to unlink ones that don't belong together. Drag cards wherever you like. Auto-arrange when it gets messy.",
            ]),
            ("Distill: summaries and key points", [
                "Open any card to see the summary, the key points, and the full text or timestamped transcript. For a two hour podcast, the key points are usually what you wanted in the first place. The timestamps link back to the exact moment in the video.",
            ]),
            ("Express: use what you know", [
                "Knowledge management is only worth it if the knowledge comes back out. In Tacit you can ask questions across your whole library and get answers with sources. You can ask the chat to draft an outline, a post, or a newsletter section from specific cards. Every card has a Copy button that gives you the title, link, summary, and key points as clean text, a .md export for your notes app, and a Share menu.",
                "There's a coaching mode in chat too, which answers more like a thinking partner than a search engine. I use it when I'm stuck on a decision and want to see what I've already read about it.",
            ]),
        ],
        "faqs": [
            ("How is Tacit different from Notion or Obsidian?", "Notion and Obsidian are great places to write, and they expect you to do the organizing. Tacit is built for collecting what other people made, like videos, articles, and threads, and it organizes that for you. Plenty of people use both: Tacit to collect and find, and the .md export to move the good stuff into their notes app."),
            ("Can I search across everything?", "Yes. Search filters the canvas live by title, tag, or full content, and the chat searches by meaning, so you can find something even when you don't remember the exact words."),
            ("Does it work for teams?", "Tacit is a personal tool. You can share a read-only view of your canvas with a link, but there's no shared team workspace."),
            ("Can I export my knowledge?", "Every card can be copied as text or opened as markdown, including the full transcript for videos."),
        ],
    },
    {
        "slug": "bookmark-manager",
        "kind": "topic",
        "nav": "Bookmark manager",
        "h1": "Bookmark Manager That Reads Your Bookmarks for You",
        "description": "Tacit is a bookmark manager that reads every link you save, writes a summary, and lets you search the content, not just the title. Works for videos, tweets, articles, and PDFs.",
        "intro": [
            "Be honest. How many of your bookmarks have you opened twice? Browser bookmarks, read-later apps, the \"saved\" tab on X, a Notes file full of links. Saving feels productive. It isn't, if you can't find the thing again, and you can't, because all you saved was a title and a URL.",
            "Tacit is a bookmark manager that actually opens the link. It reads the article, watches the video (well, reads the transcript), and keeps a summary and the full text next to the URL. So when you search, you're searching what the page said.",
        ],
        "sections": [
            ("Search the content, not the title", [
                "Normal bookmarks can only match on the page title and maybe a tag you added. That fails constantly. The video called \"Episode 214\" is the one where they explained the pricing model you're now trying to remember.",
                "Tacit stores the full text or transcript of every bookmark, and it indexes all of it by meaning. Type \"pricing model podcast\" and Episode 214 comes up. Or just ask the chat in a full sentence.",
            ]),
            ("Every kind of link, one place", [
                "Tacit handles YouTube, TikTok, Instagram, tweets and X threads, articles and blog posts, PDFs, and most webpages. For pages behind a login, like X Articles, the <a href=\"" + CHROME_EXTENSION_URL + "\">browser extension</a> saves the page as your own browser sees it.",
                "Duplicates are caught automatically. Tacit normalizes URLs, so the same article with different tracking parameters still counts as one bookmark.",
            ]),
            ("Bookmarks that connect to each other", [
                "Here's the thing a bookmark list can't show you: that the article you saved in March and the video you saved yesterday are making the same argument. Tacit puts bookmarks on a canvas and draws a line between related ones. Click any card to see its neighbors.",
                "This matters more than it sounds. Half the value of reading a lot is noticing when two sources agree, or flatly contradict each other.",
            ]),
            ("Getting the useful part out", [
                "Each bookmark has a Copy button. It gives you the title, the link, the summary, and the key points as plain text, ready to paste into a doc, a message, or a post. If you want the whole thing, the .md button opens it as markdown with the full transcript.",
            ]),
        ],
        "faqs": [
            ("Can I import my existing browser bookmarks?", "Not in bulk yet. You can add links one at a time from the web app, the iOS Shortcut, or the Chrome extension. If you have a list of links you care about, pasting the important ones in is usually worth it, because each one gets read and summarized."),
            ("What's the difference between Tacit and a read-later app?", "A read-later app saves the article so you can read it later. Tacit reads it now and gives you the summary, so you often don't need to read it later. It also handles video and connects related items, which read-later apps don't."),
            ("Does Tacit work on my phone?", "Yes. It installs as a PWA, and the iOS Shortcut lets you share a link from any app straight into your canvas."),
            ("Are my bookmarks private?", "Yes. Your bookmarks are only visible to you unless you share a specific card yourself."),
        ],
    },
    {
        "slug": "ai-bookmarking",
        "kind": "topic",
        "nav": "AI bookmarking",
        "h1": "AI Bookmarking Solution That Summarizes What You Save",
        "description": "Tacit is an AI bookmarking solution: every link you save gets an AI summary, key points, tags, and connections, and you can ask questions across all your bookmarks.",
        "intro": [
            "\"AI bookmarking\" gets used for a lot of things, and most of them are an auto-tagger stuck onto a list of links. That's fine, but it doesn't fix the real problem, which is that you saved 400 things and remember none of them.",
            "Tacit is an AI bookmarking solution where the AI does three jobs: it reads each link and summarizes it, it connects each link to related ones you've already saved, and it answers questions across all of them with citations.",
        ],
        "sections": [
            ("What the AI does to each bookmark", [
                "When you save a link, Tacit extracts the content. For articles it pulls the clean text. For YouTube it fetches the transcript. For TikTok and Instagram it transcribes the audio. Then it writes a title, a two or three sentence summary, key points, a category, tags, and a list of the people and organizations mentioned.",
                "All of that is stored next to the original link, and you can open the card to see the full text or the timestamped transcript any time.",
            ]),
            ("AI connections between bookmarks", [
                "Every saved item is embedded and compared to everything else in your library. Items that are close in meaning get linked on the canvas automatically. You end up with a map of what you've been reading about, built without you tagging anything.",
            ]),
            ("Chat with your bookmarks", [
                "Ask \"what have I saved about onboarding emails?\" and Tacit finds the relevant cards by meaning, reads them, and answers, with each source listed. Ask \"what did I add this week?\" and it answers in order of when you saved things. If your bookmarks don't cover the question, it can search the web and tell you which part of the answer came from outside your library.",
                "You can also ask it to do something with your bookmarks, like compare two of them, or turn three cards into a short summary you can send to a friend.",
            ]),
            ("Where AI bookmarking falls short", [
                "I'd rather say this upfront. AI summaries are good, not perfect. For something you're going to quote or rely on, open the card and check the full text, which is always there. And extraction depends on the source. A page that blocks bots may come in thin; the Chrome extension usually fixes that because it saves what your own browser sees.",
            ]),
        ],
        "faqs": [
            ("Which AI model does Tacit use?", "Tacit uses Anthropic's Claude models for summaries, tags, and chat, and a local embedding model for finding related items."),
            ("Can the AI see my bookmarks when answering?", "Yes, that's the point of the chat. It searches your own saved items to answer, and lists which ones it used. Your library is private to your account."),
            ("Does the AI work on videos?", "Yes. It summarizes YouTube, TikTok, and Instagram videos from their transcripts, and you can ask questions about what was said."),
            ("Is there a free plan?", "Yes, you can start for free. Paid plans raise the usage limits."),
            ("What happens if a page blocks bots?", "Tacit tries a few extraction methods, including rendering the page in a real browser. If a site still blocks it, save the page with the Chrome extension instead. It sends the page exactly as your browser already shows it, so there's nothing to block."),
        ],
    },
    {
        "slug": "copy-and-post",
        "kind": "topic",
        "nav": "Copy and post",
        "h1": "Copy and Post: Turn What You Saved Into Posts",
        "description": "Save a video, thread, or article in Tacit, then copy a clean summary with key points and a link, and post it to LinkedIn, X, or anywhere else in a couple of clicks.",
        "intro": [
            "A lot of good posts start the same way. You watched something, or read something, and you have a take on it. Then you spend twenty minutes scrubbing back through the video to find the quote, rewriting the summary, and digging up the link. Most of the time you give up and the take dies in your head.",
            "Tacit makes copy and post the short version of that. Save the source. Open the card. Hit Copy. You have the title, the link, a tight summary, and the key points on your clipboard, and you can paste them straight into a post and add your angle.",
        ],
        "sections": [
            ("What the Copy button gives you", [
                "Every card in Tacit has a Copy button. It puts this on your clipboard as plain text: the title, the source URL, the summary, a bulleted list of key points, and a link to a public page for that item. Plain text means it pastes cleanly into LinkedIn, X, Threads, Slack, an email, or a doc with no formatting junk.",
                "For long videos, that summary and key point list is usually the hard part of the post. Your job is the opinion on top.",
            ]),
            ("Share without the copy step", [
                "If you just want to pass something along, use the Share menu on any card. It has X, LinkedIn, Facebook, WhatsApp, and Reddit, plus your phone's native share sheet. It shares a public page for the item, with the summary, key points, and transcript, and a proper link preview image.",
                "One annoying detail: LinkedIn's share link doesn't accept prefilled text anymore. So when you share to LinkedIn, Tacit copies the caption to your clipboard and you paste it into the post box. It's one extra paste. I'd fix it if LinkedIn let me.",
            ]),
            ("Drafting a post from your sources", [
                "Sometimes one source isn't enough. Ask the chat something like \"draft a LinkedIn post on remote onboarding using the three articles I saved last week.\" It finds the cards, writes a draft, and lists the sources it used, so you can check the facts before you post anything.",
                "Treat it as a first draft. A post in your own voice still does better than a post that sounds like everyone else's AI.",
            ]),
            ("What Tacit doesn't do", [
                "Tacit doesn't post for you, doesn't schedule posts, and doesn't connect to your social accounts. You copy, you paste, you post. That's deliberate. It keeps your accounts out of it, and it means the last look before anything goes out is yours.",
            ]),
        ],
        "faqs": [
            ("Can Tacit post directly to LinkedIn or X?", "No. Tacit copies a clean summary to your clipboard or opens the network's own share window. You do the posting, from your own account."),
            ("Does the copied text include a link back to the source?", "Yes. It includes the original source URL and a link to a public Tacit page for the item."),
            ("Can I copy a full video transcript?", "Use the .md button on the card. It opens the full transcript as markdown, with timestamps that link back to the moment in the video."),
            ("Will people see my other saved items when I share one?", "No. Sharing one card shares only that card's page. The rest of your canvas stays private."),
        ],
    },
    {
        "slug": "publish",
        "kind": "topic",
        "nav": "Publish",
        "h1": "Publish Summaries and Transcripts as Shareable Pages",
        "description": "Publish any saved video, article, or thread from Tacit as a clean public page with summary, key points, and transcript, or export it as markdown to publish anywhere.",
        "intro": [
            "Sometimes you don't want to write a whole post. You want to hand someone the useful version of a two hour interview and let them read it in three minutes. That's a publishing job, just a small one.",
            "Tacit lets you publish any card you've saved as a public page, with the summary, the key points, and for videos the full timestamped transcript. Or export it as markdown and publish it wherever you already write.",
        ],
        "sections": [
            ("Public pages for any card", [
                "Open a card and hit Share. You get a link to a clean public page for that item: the title, the source, an embedded video when there is one, the summary, key points, and the full transcript or text. It has proper preview tags, so when you drop the link into LinkedIn, X, Slack, or iMessage, it unfurls with a title and image.",
                "These links are unguessable and aren't listed anywhere, so a card is only seen by people you give the link to.",
            ]),
            ("Publish to the Tacit landing page", [
                "If you want a card to be seen more widely, there's a toggle on every card called \"Add to landing page.\" Turn it on and that card appears in the \"Fresh off the canvas\" board on Tacit's homepage. Turn it off and it's gone. Nothing is ever added there unless you flip that switch yourself.",
            ]),
            ("Export as markdown", [
                "The .md button on every card opens it as markdown: a heading, the source link, the summary, key points, and the transcript with clickable timestamps. Paste that into a blog editor, Ghost, Substack, a GitHub README, Obsidian, or a docs site. Markdown is the closest thing to a universal publishing format, which is why I picked it.",
            ]),
            ("Publish a whole canvas", [
                "You can also share your entire canvas as a read-only link. People can pan around, open cards, and see how things connect, but they can't change anything. It works well for a reading list on a topic, or for showing a team what you've been researching.",
                "You can revoke a canvas link whenever you want, and it stops working right away.",
            ]),
        ],
        "faqs": [
            ("Is publishing a card the same as making my account public?", "No. You publish one card at a time. Everything else stays private."),
            ("Can I publish a YouTube transcript?", "Yes. Video cards publish with the embedded video, an AI summary, key points, and the full transcript with timestamps."),
            ("Can I unpublish something?", "Yes. Turn off \"Add to landing page\" to remove a card from the homepage, and revoke a canvas share link to disable it."),
            ("Can I publish to my own blog?", "Use the .md export and paste it into your blog editor. Tacit doesn't connect to blogging platforms directly."),
            ("Who can see a published card?", "Anyone you send the link to. The link is long and random, so nobody finds it by guessing, and it isn't listed in search engines or in Tacit's sitemap. If you want a card in front of more people, that's what the landing page toggle is for."),
            ("What does a published page look like?", "A clean reading page in Tacit's light theme: the title and source at the top, the video embedded if there is one, then the summary, key points, and the full transcript or text. There's a share row at the bottom so readers can pass it on."),
        ],
    },
    {
        "slug": "newsletter-research",
        "kind": "topic",
        "nav": "Newsletter research",
        "h1": "Newsletter Research Tool for Writers Who Read a Lot",
        "description": "Tacit is a newsletter research tool: collect sources all week, get summaries and connections automatically, and draft your newsletter from what you saved.",
        "intro": [
            "If you write a newsletter, you know where the time goes. It isn't the writing. It's the Sunday night hunt for the five links you meant to include, half of which are in an X bookmark, one in a podcast app, and one you're pretty sure was a TikTok.",
            "Tacit is a newsletter research tool for that problem. Save sources all week, from any app. By the time you sit down to write, every source is summarized, sorted by topic, and connected to the related ones. You start from a pile of notes, not a blank page.",
        ],
        "sections": [
            ("Collect all week, from anywhere", [
                "Share a link to Tacit from your phone with the iOS Shortcut, save the page you're reading with the <a href=\"" + CHROME_EXTENSION_URL + "\">Chrome extension</a>, or paste a URL into the web app. Videos, podcasts on YouTube, tweets and X threads, articles, PDFs. It all goes to one canvas.",
                "Each source gets a summary and key points shortly after you save it, which means you're never staring at a link wondering why you saved it.",
            ]),
            ("Find this issue's story", [
                "When you sit down to write, open the chat and ask \"what did I save this week?\" Tacit lists your recent saves in order. Then ask the better question: \"what themes keep showing up?\" Because related items are linked on the canvas, you can usually see the shape of the issue before you write a word. Three cards clustered together is a section.",
            ]),
            ("Draft from your own sources", [
                "Ask the chat to outline the issue from specific cards, or to write a first pass at a section. It cites the cards it used, so every claim traces back to a real source and a real link. Then rewrite it in your voice. Readers subscribed to you, not to a model.",
                "For each link you include, the Copy button gives you the title, URL, and a short summary to paste into your newsletter editor. That alone saves me most of the formatting time on a links roundup.",
            ]),
            ("Works with Substack, Beehiiv, Ghost, and the rest", [
                "Tacit doesn't send newsletters and doesn't connect to your newsletter platform. It's the research and drafting layer before that. Copy text out, or use the .md export, and paste it into whatever editor you publish from.",
            ]),
        ],
        "faqs": [
            ("Can Tacit send my newsletter?", "No. Tacit is where you collect and research. You write and send from Substack, Beehiiv, Ghost, or whatever you use."),
            ("Can I ask what I saved in a specific week?", "Yes. The chat understands time. Ask what you saved recently, this week, or this month, and it answers in order."),
            ("Will it make up sources?", "The chat answers from your saved cards and lists them. If it uses web search, it says which parts came from the web. Still, check anything you're going to publish."),
            ("Can I share my research with readers?", "Yes. Share any card as a public page with its summary and key points, or link a read-only view of your canvas."),
            ("How is this different from a newsletter swipe file?", "A swipe file is a list you maintain by hand. Tacit fills itself in as you save, writes the summary for each item, and shows you which ones relate. You still decide what goes in the issue."),
        ],
    },
    {
        "slug": "for/linkedin",
        "kind": "platform",
        "nav": "LinkedIn",
        "h1": "Tacit for LinkedIn: Save Sources, Write Better Posts",
        "description": "Use Tacit to save the videos, articles, and threads behind your LinkedIn posts, copy clean summaries, and draft posts from your own sources.",
        "intro": [
            "The LinkedIn posts that do well usually have something underneath them. A podcast you listened to, a report you read, a thread that changed your mind. The post is your take. The source is what makes the take worth reading.",
            "Tacit is where you keep those sources so they're ready when you want to post.",
        ],
        "sections": [
            ("Save the source when you find it", [
                "Saw a good video on your commute? Share it to Tacit from your phone. Reading a long report at your desk? Save it with the Chrome extension. Tacit pulls in the content, summarizes it, and puts it on your canvas next to related things you've saved.",
                "Later, when you want to write about the topic, you don't need to remember where you saw it. Search or ask the chat.",
            ]),
            ("Copy, paste, add your take", [
                "Open the card and hit Copy. You get the title, the link, a short summary, and the key points as plain text that pastes cleanly into the LinkedIn post box. Delete what you don't need and add what you think. That's the <a href=\"/copy-and-post\">copy and post</a> workflow, and it's most of what I use Tacit for on LinkedIn.",
                "If you just want to share the item, the Share menu has a LinkedIn option. LinkedIn no longer accepts prefilled post text, so Tacit copies the caption for you and you paste it in. The link you share goes to a public page with the summary and key points, and it shows a proper preview card in the feed.",
            ]),
            ("Draft from more than one source", [
                "Posts that pull together two or three sources tend to be better than posts about one. Ask the chat to draft a LinkedIn post from specific cards and it'll write a first version with the sources listed. Then make it sound like you. People on LinkedIn can smell generic AI copy from a long way off, and it doesn't do you any favors.",
            ]),
            ("Build a body of work", [
                "Over months, your canvas turns into a map of what you know about your field. That's useful well beyond posting: for interviews, for talks, for remembering what you actually think about a topic. Tacit also remembers people you mention, so you can keep notes on the contacts behind the content.",
            ]),
        ],
        "faqs": [
            ("Does Tacit post to LinkedIn for me?", "No. Tacit doesn't connect to your LinkedIn account. You copy the text or use the share link, and post yourself."),
            ("Will the link preview look good on LinkedIn?", "Yes. Public Tacit pages include the tags LinkedIn uses to build a preview card with a title and image."),
            ("Can I save LinkedIn posts into Tacit?", "Public LinkedIn pages can be saved like any other link. For anything behind a login, the Chrome extension saves the page as your browser sees it."),
            ("Is it OK to post AI-drafted content on LinkedIn?", "That's your call, but here's mine: use the draft for structure and facts, and write the opinion yourself. The sources are the part Tacit is good at. The take is the part your network follows you for."),
            ("Does Tacit help with LinkedIn video?", "If you save a YouTube video or a public video page, Tacit transcribes it, so you can quote exactly what was said in your post without scrubbing back through it."),
        ],
    },
    {
        "slug": "for/x",
        "kind": "platform",
        "nav": "X (Twitter)",
        "h1": "Tacit for X: Save Threads and Turn Them Into Posts",
        "description": "Save tweets, X threads, and X Articles to Tacit with summaries and full text, find them again by meaning, and share or draft posts from what you saved.",
        "intro": [
            "X bookmarks are where good threads go to die. You tap the bookmark icon, you feel like you did something, and three weeks later you scroll through 200 bookmarks looking for one you only half remember.",
            "Tacit gives your X saves somewhere better to live. Every tweet, thread, and X Article you save gets its full text pulled in and summarized, so you can search what it said, not just who said it.",
        ],
        "sections": [
            ("Saving from X", [
                "Paste the link to a tweet or thread into Tacit, or share it from the X app to the iOS Shortcut. Tacit renders the page and pulls out the text. X Articles and anything else that needs you to be logged in work best with the Save to Tacit Chrome extension, which saves the page exactly as your own browser shows it.",
                "Each save gets a summary, key points, tags, and connections to related items on your canvas, including the YouTube videos and articles you saved on the same topic.",
            ]),
            ("Finding that thread again", [
                "Search the canvas by any word in the thread, or ask the chat in a sentence: \"that thread about cold email subject lines\" works. The chat answers with links to the cards it found, so you can open the original in one click.",
            ]),
            ("Posting back to X", [
                "When you want to share something, the Share menu on any card has an X option that opens a post with the title and a link to a public page for that item. If you'd rather write your own post, hit Copy to grab the summary and key points, and quote the bits that matter. See <a href=\"/copy-and-post\">copy and post</a> for how that works.",
                "You can also ask the chat to draft a thread from a few cards. Keep it as a draft until you've rewritten it. Threads that sound like a person still beat threads that sound like a press release.",
            ]),
            ("Why not just use X bookmarks?", [
                "X bookmarks are fine for the next hour. They don't have search worth using, they don't connect to anything outside X, and if a thread gets deleted, it's gone. In Tacit you keep the text, it sits next to everything else you're learning about the same topic, and you can ask questions across all of it.",
            ]),
        ],
        "faqs": [
            ("Can Tacit import my X bookmarks?", "Not automatically. Save the threads you care about one at a time from the app, share sheet, or extension."),
            ("Does it save the whole thread or just the first tweet?", "Tacit pulls the text of the page it loads, and for logged-in content the Chrome extension captures what your browser shows. Very long threads are best saved with the extension."),
            ("Can I save X Articles?", "Yes, with the Chrome extension, since X Articles usually need you to be logged in."),
            ("What if the original tweet gets deleted?", "The text Tacit pulled in when you saved it stays on your card. The link back to X will stop working, but you still have what it said."),
            ("Can I see which threads relate to each other?", "Yes. Related saves are linked on the canvas automatically, across sources, so a thread and a YouTube video on the same idea end up connected."),
        ],
    },
    {
        "slug": "for/substack",
        "kind": "platform",
        "nav": "Substack",
        "h1": "Tacit for Substack: Research Your Newsletter in One Place",
        "description": "Substack writers use Tacit to collect sources all week, read AI summaries, find themes across what they saved, and draft newsletter sections from their own research.",
        "intro": [
            "Writing a Substack every week is mostly a research problem. You need something worth saying, and you need the sources to back it up. Both come from reading a lot and keeping track of it, and the keeping track part is where it falls apart.",
            "Tacit is a research canvas for that. Save everything you read and watch during the week, and come back to it summarized, sorted, and connected.",
        ],
        "sections": [
            ("Collect during the week", [
                "Save from anywhere: the iOS Shortcut from your phone, the Chrome extension on desktop, or paste a link into the web app. Tacit handles articles, YouTube videos and podcasts, tweets and X threads, TikToks, PDFs, and other Substack posts. Each one gets a summary and key points, so a week of saves turns into a week of notes.",
            ]),
            ("Find the angle", [
                "Before you write, open the canvas. Related items are linked automatically, so clusters stand out: four saves about the same story is probably your lead. Ask the chat \"what did I save this week?\" or \"what are the common threads in my saves about AI regulation?\" and it answers with the cards it used.",
                "This is where I think Tacit earns its place. Seeing two sources disagree, side by side, is often the whole newsletter.",
            ]),
            ("Draft in Tacit, publish on Substack", [
                "Ask the chat for an outline or a rough section based on specific cards. It lists its sources, so you can check every claim. For a links roundup, use Copy on each card to grab the title, link, and a short summary, and paste them into the Substack editor. For longer quotes or a full transcript, use the .md export.",
                "Tacit doesn't connect to Substack and won't publish for you. You write and send from Substack as usual. More on the full workflow on the <a href=\"/newsletter-research\">newsletter research</a> page.",
            ]),
            ("Give readers the source material", [
                "If you discussed a long interview, share a public Tacit page for it with the summary, key points, and transcript. Readers who want to go deeper can, without sitting through two hours of video.",
            ]),
        ],
        "faqs": [
            ("Does Tacit integrate with Substack?", "No direct integration. Tacit is where you research and draft; you copy or export text and publish from Substack."),
            ("Can I save other people's Substack posts?", "Yes. Public Substack posts save like any other article, with full text and a summary."),
            ("Can I use it for Beehiiv or Ghost instead?", "Yes. Nothing in Tacit is Substack specific. Copy and markdown export paste into any editor."),
            ("How many sources can I save in a week?", "Free accounts have usage limits that fit light use. If you save dozens of long videos a week, a paid plan raises those limits."),
            ("Can I find something I saved months ago for a new issue?", "Yes, and this is where it pays off over time. Search by any word in the content, or ask the chat about a topic, and older saves come up next to new ones. A lot of good issues come from connecting something from this week to something from last spring."),
            ("Will my readers know I used AI?", "Only if you paste a draft unchanged. Tacit's summaries are notes for you. What you publish is up to you, and it reads better when it's in your words."),
        ],
    },
]

PAGES_BY_SLUG = {p["slug"]: p for p in PAGES}
TOPIC_PAGES = [p for p in PAGES if p["kind"] == "topic"]
PLATFORM_PAGES = [p for p in PAGES if p["kind"] == "platform"]

GUIDES_SLUG = "guides"
GUIDES_H1 = "Tacit Guides: Second Brain, Bookmarking, and Publishing"


def page_url(slug: str) -> str:
    return f"{SITE}/{slug}"


def page_title(page: dict) -> str:
    # Step 2: title tag is the search term, said plainly. Step 3: h1 matches it.
    return f"{page['h1']} | Tacit"


def _text_of(fragment: str) -> str:
    """Strip tags for word counting / JSON-LD plain text."""
    import re
    return html.unescape(re.sub(r"<[^>]+>", "", fragment))


def page_word_count(page: dict) -> int:
    parts = list(page["intro"])
    for heading, paras in page["sections"]:
        parts.append(heading)
        parts.extend(paras)
    for q, a in page["faqs"]:
        parts.extend([q, a])
    return sum(len(_text_of(p).split()) for p in parts)


def _ld_json(obj) -> str:
    # Same "</" escaping as build_transcript_html's JSON-LD block.
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


_STYLE = """
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body { background: #F5EEEA; color: #2E2627; font-family: 'Hanken Grotesk', sans-serif; }
  ::selection { background: #BC4128; color: #FDF4EE; }
  em, i { font-style: normal; }
  a { color: #A5341F; }
  .sp-nav { position: sticky; top: 0; z-index: 50; display: flex; align-items: center; justify-content: space-between; padding: 18px 40px; background: rgba(245,238,234,0.9); backdrop-filter: blur(12px); border-bottom: 1px solid rgba(31,26,27,0.10); }
  .sp-brand { display: flex; align-items: center; gap: 12px; text-decoration: none; }
  .sp-brand span { font-family: 'Newsreader', serif; font-weight: 500; font-size: 20px; letter-spacing: 0.24em; color: #2E2627; }
  .sp-cta { font-family: 'IBM Plex Mono', monospace; font-size: 12.5px; color: #FDF4EE; background: #BC4128; padding: 9px 16px; border-radius: 2px; text-decoration: none; }
  .sp-main { max-width: 760px; margin: 0 auto; padding: 56px 24px 24px; }
  .sp-crumbs { font-family: 'IBM Plex Mono', monospace; font-size: 12px; color: #6B5F60; margin-bottom: 28px; }
  .sp-crumbs a { color: #6B5F60; text-decoration: none; }
  h1 { font-family: 'Newsreader', serif; font-weight: 500; font-size: 48px; line-height: 1.08; letter-spacing: -0.015em; margin: 0 0 28px; color: #1F1A1B; }
  h2 { font-family: 'Newsreader', serif; font-weight: 500; font-size: 28px; line-height: 1.2; margin: 48px 0 14px; color: #1F1A1B; }
  h3 { font-size: 17px; font-weight: 600; margin: 26px 0 8px; color: #1F1A1B; }
  p { font-size: 18px; line-height: 1.68; color: #453B3C; margin: 0 0 18px; }
  .sp-lede p:first-child { font-size: 20px; color: #2E2627; }
  .sp-start { display: inline-block; margin: 14px 0 8px; font-family: 'IBM Plex Mono', monospace; font-size: 14px; color: #FDF4EE; background: #BC4128; padding: 14px 26px; border-radius: 2px; text-decoration: none; }
  .sp-links { margin-top: 56px; padding-top: 32px; border-top: 1px solid rgba(31,26,27,0.12); }
  .sp-links h2 { margin-top: 0; font-size: 22px; }
  .sp-links ul { list-style: none; padding: 0; margin: 0 0 28px; display: flex; flex-wrap: wrap; gap: 10px; }
  .sp-links a { display: inline-block; font-family: 'IBM Plex Mono', monospace; font-size: 13px; color: #453B3C; text-decoration: none; border: 1px solid rgba(31,26,27,0.18); border-radius: 2px; padding: 8px 13px; background: #EDE4DE; }
  .sp-links a:hover { border-color: #BC4128; color: #A5341F; }
  .sp-hub li { margin-bottom: 22px; }
  .sp-hub a.t { font-family: 'Newsreader', serif; font-size: 23px; color: #1F1A1B; }
  .sp-hub p { margin: 6px 0 0; font-size: 16px; }
  footer { max-width: 760px; margin: 40px auto 0; padding: 32px 24px 56px; border-top: 1px solid rgba(31,26,27,0.10); font-family: 'IBM Plex Mono', monospace; font-size: 12px; color: #6B5F60; display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
  footer a { color: #6B5F60; text-decoration: none; }
  @media (max-width: 640px) {
    .sp-nav { padding: 14px 16px; }
    .sp-main { padding: 36px 16px 16px; }
    h1 { font-size: 34px; }
    h2 { font-size: 24px; }
    p { font-size: 17px; }
    footer { padding: 28px 16px 48px; }
  }
"""

_LOGO = '<svg width="26" height="26" viewBox="0 0 34 34" fill="none" aria-hidden="true"><path d="M3 33 V3 H31 V31 H11 V11 H23 V23 H17.5" stroke="#BC4128" stroke-width="2.6" stroke-linecap="square"/></svg>'


def _shell(title: str, description: str, canonical: str, body: str, ld_blocks: list) -> str:
    t = html.escape(title)
    d = html.escape(description)
    c = html.escape(canonical)
    ld = "\n".join(f'<script type="application/ld+json">{_ld_json(b)}</script>' for b in ld_blocks)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{c}">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:url" content="{c}">
<meta property="og:type" content="website">
<meta property="og:image" content="{SITE}/static/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{SITE}/static/og-image.png">
<link rel="icon" type="image/png" sizes="32x32" href="/static/favicon-32.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,400;6..72,500;6..72,600&family=Hanken+Grotesk:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{_STYLE}</style>
{ld}
</head>
<body>
<nav class="sp-nav">
  <a href="/" class="sp-brand">{_LOGO}<span>TACIT</span></a>
  <a href="/sign-in" class="sp-cta">Open Tacit</a>
</nav>
{body}
<footer>
  <span>Tacit: a personal knowledge canvas, with AI built in</span>
  <span><a href="/guides">All guides</a> &nbsp;/&nbsp; <a href="/">Home</a> &nbsp;/&nbsp; <a href="/sign-in">Sign in</a></span>
</footer>
</body>
</html>"""


def _link_list(pages: list) -> str:
    return "<ul>" + "".join(
        f'<li><a href="/{p["slug"]}">{html.escape(p["nav"])}</a></li>' for p in pages
    ) + "</ul>"


def _org_ld() -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": "Tacit",
        "url": SITE,
        "applicationCategory": "ProductivityApplication",
        "operatingSystem": "Web, iOS, Android",
        "description": "A personal knowledge canvas: save any URL, get summaries and automatic connections, and chat with everything you've saved.",
        "sameAs": [CHROME_EXTENSION_URL],
    }


def _breadcrumb_ld(items: list) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": url}
            for i, (name, url) in enumerate(items)
        ],
    }


def build_seo_page_html(page: dict) -> str:
    canonical = page_url(page["slug"])
    is_platform = page["kind"] == "platform"

    intro = "".join(f"<p>{p}</p>" for p in page["intro"])
    sections = "".join(
        f"<h2>{html.escape(h)}</h2>" + "".join(f"<p>{p}</p>" for p in paras)
        for h, paras in page["sections"]
    )
    faqs = "".join(
        f"<h3>{html.escape(q)}</h3><p>{a}</p>" for q, a in page["faqs"]
    )

    # Step 5: topic pages link every platform page and the other topics;
    # platform pages link every topic page and the other platforms.
    if is_platform:
        primary_heading, primary = "What Tacit does", TOPIC_PAGES
        secondary_heading = "Other places you post"
        secondary = [p for p in PLATFORM_PAGES if p is not page]
    else:
        primary_heading, primary = "Using Tacit where you post", PLATFORM_PAGES
        secondary_heading = "Related"
        secondary = [p for p in TOPIC_PAGES if p is not page]

    crumb_mid = ("Guides", f"{SITE}/{GUIDES_SLUG}")
    crumbs_html = (
        f'<div class="sp-crumbs"><a href="/">Tacit</a> / <a href="/{GUIDES_SLUG}">Guides</a> / '
        f'{html.escape(page["nav"])}</div>'
    )

    body = f"""<main class="sp-main">
  {crumbs_html}
  <article>
    <h1>{html.escape(page["h1"])}</h1>
    <div class="sp-lede">{intro}</div>
    <a class="sp-start" href="/sign-in">Start your canvas, free →</a>
    {sections}
    <h2>Questions people ask</h2>
    {faqs}
    <a class="sp-start" href="/sign-in">Try Tacit free →</a>
  </article>
  <section class="sp-links">
    <h2>{primary_heading}</h2>
    {_link_list(primary)}
    <h2>{secondary_heading}</h2>
    {_link_list(secondary)}
  </section>
</main>"""

    ld = [
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": page["h1"],
            "description": page["description"],
            "url": canonical,
            "isPartOf": {"@type": "WebSite", "name": "Tacit", "url": SITE},
            "about": {"@type": "SoftwareApplication", "name": "Tacit", "url": SITE},
        },
        _breadcrumb_ld([("Tacit", SITE + "/"), crumb_mid, (page["nav"], canonical)]),
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": _text_of(a)},
                }
                for q, a in page["faqs"]
            ],
        },
        _org_ld(),
    ]
    return _shell(page_title(page), page["description"], canonical, body, ld)


def build_guides_hub_html() -> str:
    canonical = f"{SITE}/{GUIDES_SLUG}"

    def items(pages):
        return "".join(
            f'<li><a class="t" href="/{p["slug"]}">{html.escape(p["h1"])}</a>'
            f'<p>{html.escape(p["description"])}</p></li>'
            for p in pages
        )

    body = f"""<main class="sp-main">
  <div class="sp-crumbs"><a href="/">Tacit</a> / Guides</div>
  <h1>{html.escape(GUIDES_H1)}</h1>
  <p>Tacit is a personal knowledge canvas. You drop in links to videos, articles, threads, and PDFs, and it summarizes them, connects related ones, and lets you ask questions across everything you saved. These guides cover what it's for and how people use it.</p>
  <section class="sp-hub">
    <h2>What Tacit does</h2>
    <ul style="list-style:none;padding:0">{items(TOPIC_PAGES)}</ul>
    <h2>Where you post</h2>
    <ul style="list-style:none;padding:0">{items(PLATFORM_PAGES)}</ul>
  </section>
  <a class="sp-start" href="/sign-in">Start your canvas, free →</a>
</main>"""

    ld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": GUIDES_H1,
            "url": canonical,
            "hasPart": [{"@type": "WebPage", "name": p["h1"], "url": page_url(p["slug"])} for p in PAGES],
        },
        _breadcrumb_ld([("Tacit", SITE + "/"), ("Guides", canonical)]),
        _org_ld(),
    ]
    return _shell(
        f"{GUIDES_H1} | Tacit",
        "Guides to Tacit as a second brain app, knowledge management tool, AI bookmark manager, and research tool for LinkedIn, X, and Substack writers.",
        canonical,
        body,
        ld,
    )
