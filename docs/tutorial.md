# Pyzet tutorial

## Disclaimer for a Windows user

This instruction is written with a Linux user in mind. If you're on
Windows, and you don't want to use
[WSL2](https://docs.microsoft.com/en-us/windows/wsl/install), you can
still follow it, but it will be much easier, if you do it using Git Bash
that comes with Git for Windows. With that, all commands will be very
similar, and the main difference will be the location of your home
folder which is:

    C:/Users/<your-username>

Note that we're using forward slashes `/` and not backslashes `\`.
Please do the same in your config file, regardless of your platform.

## Installation and initial configuration

Install pyzet, as it's described in the [main
readme](https://github.com/tpwo/pyzet#installation). Run `pyzet`
command to see if it is installed correctly. You should see a usage
hint:

    $ pyzet
    usage: pyzet [-h] <here will a list of flags and available commands>

For more detailed information, you can always use `-h/--help` flag: `pyzet
-h`.

Now, create a config file as described in the main readme, so you can
initialize your ZK repo

    $ pyzet init
    Initialized empty Git repository in /home/<your-username>/zet/.git/

## Zettelkasten with Git

The idea behind pyzet is that each ZK repository is also a Git
repository to have ZK history under control. It also opens an ability to
easily backup it to any Git hosting of your choice.

To use some of the Git interaction commands you have it set up correctly
(at the beginning, setting [commit name and
email](https://git-scm.com/book/en/v2/Getting-Started-First-Time-Git-Setup)
will be enough).

Probably, a convenient approach for creating a Git remote is to create a
private `zet` repository on any online Git hosting of your choice. Then,
you can easily point to it with this Git command:

    git -C ~/zet remote add origin https://some-git-hosting/your-username/zet

After that, `pyzet remote` shows the URL of this remote (SSH URLs like
`git@...` are shown as HTTPS).

Pyzet comes with a few more commands that allow for easier interaction
with Git, and they will be discussed later in this tutorial.

## Basic interaction with zettels

Now, you can proceed with adding your first zettel with `pyzet add`.

The text editor should open. By default, it is editor defined by `EDITOR` or
`VISUAL` env variables. If you prefer something else, you can add another line
to the config file:

    editor: <path-to-your-editor>

Not every editor might work seamlessly with pyzet. In the [supported
editors](https://github.com/tpwo/pyzet/blob/main/docs/supported-editors.md)
document you can see a list of editors with some comments about their
compatibility.

Once you're happy with the text editor, add some example text using
[Markdown](https://commonmark.org/) syntax:

```markdown
# This is my first zettel created with pyzet

The above line is the title of this zettel, and this is part of
its contents. It's a good practice to wrap lines like that, so zettels
are easier to read in the terminal.

Refs:

* This way you can add links\
  <https://github.com/tpwo/pyzet>

Tags:

    #tutorial
```

You can see that we used a special syntax to add a link. You can read
more about it in the [formatting
guidelines](https://github.com/tpwo/pyzet/blob/main/docs/zettel-formatting.md#references),
but note that at this point it's only a convention.

Save the file and exit from your editor. You should see a similar
output:

    $ pyzet add
    [main (root-commit) 7d40260] This is my first zettel created with pyzet
    1 file changed, 14 insertions(+)
    create mode 100644 docs/20220126232605/README.md
    20220126232605 was created

Now, you can run `pyzet edit` to open your zettel once more.
Here you can edit it.

Now, let's make a second zettel with `pyzet add`:

```markdown
# This is my second zettel

A short one linking to my [first note](../20220126232605).

Tags:

    #tutorial #example-tag
```

Again, you can show it with `pyzet edit`.

You might ask, "well, how can I show the first zettel now?". The
behavior of `pyzet edit` is simple: by default it shows the zettel with
the highest ID (i.e. the last one). To see older zettels, you have to
point to them, e.g. with an ID.

But how can you obtain the ID of the first zettel? It's a pretty long
number, right?

The simplest way is to show a list of all zettels, and copy it. You can
do it with `pyzet list`:

    $ pyzet list
    2022-01-26 23:27:16 -- This is my second zettel
    2022-01-26 23:26:05 -- This is my first zettel created with pyzet

Passing `--no-pretty` shows actual folder names in `docs` folder of your zet repo:

    $ pyzet list --no-pretty
    20220126232716 -- This is my second zettel
    20220126232605 -- This is my first zettel created with pyzet

To see which other zettels link to the first one, run:

    $ pyzet list --links-to 20220126232605
    2022-01-26 23:27:16 -- This is my second zettel

This looks for relative Markdown links like
`[first note](../20220126232605)` in the text of each zettel.
Links to the note's README and to a section also work. A zettel appears
only once, even when it links to the same note several times.

As you might have guessed, these numbers are not random.
They follow special timestamp format that consists of the current
year, month, day, hour, minute, and second in this very exact order.
The hour, though, will most likely not match your local time.
This is done on purpose -- we use UTC+0 to make sure
that each ID is unique (at least, as long as you
don't try to create multiple zettels at the same second :p)

You can see that my ID of the first zettel was `20220126232605`. We can
now paste it to the `edit` command:

    pyzet edit --id 20220126232605

Usually it's much easier to use keywords instead:

    $ pyzet edit terminal
    [1] 2022-01-26 23:26:05 -- This is my first zettel created with pyzet
    Continue? (Y/n):    # <enter `n` to abort, or press enter to continue>

If multiple zettels share the same keyword, you're presented with a list to choose from.
Newest zettels are always showed first:

    $ pyzet edit zettel
    [1] 2022-01-26 23:27:16 -- This is my second zettel
    [2] 2022-01-26 23:26:05 -- This is my first zettel created with pyzet
    #?    # <enter number, e.g. `2` to edit zettel of your choice or enter to abort>

In both cases you can also safely abort with Ctrl+C.

## Rage quit option

If you ever mess up during the editing of your zettel or you would like
to cancel adding of the new zettel, there is always a way to withdraw:
remove *everything* from a zettel. This aborts the adding/editing
process making no actual changes on the drive, and in the Git repo.

## Tags

As you might saw, we added some tags in our zettels. There is a `pyzet
tags` command that allows you to interact with them:

    $ pyzet tags
    2       #tutorial
    1       #example-tag

The number shows how many times each tag was used in your Zettelkasten
repository. You can use it to maintain more coherent tag naming over
time. There are also some additional options, you can see them with
`pyzet tags -h` (and this is true for almost every command, BTW).

## Removing zettels

There is also `pyzet rm` command that allows you to remove a zettel.
You choose the zettel in the same way as with `pyzet edit`: provide its
ID with `--id`, or use keywords. Without either, it takes the newest
zettel. It always asks for confirmation. E.g. to remove my second zettel
we can run the following:

    $ pyzet rm --id 20220126232716
    20220126232716 `This is my second zettel` will be deleted including all files that might be inside.
    Are you sure? (y/N): y
    /home/<your-username>/zet/docs/20220126232716/README.md was removed
    [main 009b935] RM: This is my second zettel
    1 file changed, 7 deletions(-)
    delete mode 100644 docs/20220126232716/README.md
    20220126232716 was removed

As you can see, we had to confirm the deletion with `y` (capitalization
matters). Pressing `Enter` or any other key will abort the process.

Because pyzet uses Git, the removed zettel is still available in the Git
history. In order to completely remove it, you need to purge it
completely from the Git history which means that you need to rewrite it
(i.e. remove any commit that involved adding/editing such zettel, and
rebase commits that happened later).

## More interaction with Git repo

Pyzet ships with a few commands that make it easier to interact with a
Git repo. The work is always done by Git executable itself -- pyzet
calls it with the correct parameters.

The simplest command is `pyzet status` -- it runs `git status` in
your ZK repo:

    $ pyzet status
    On branch main
    nothing to commit, working tree clean

### Push and pull from Git remote

For the remaining Git-interaction commands, you have to make sure that
your Git configuration including name, email, and remote is correct.

Once you're ready, you can try out these commands:

* `pyzet push` -- runs `git push` in your ZK repo
* `pyzet pull` -- runs `git pull --rebase` in your ZK repo

By default, these commands probably won't work for you because you have
to tell Git which remote branch it should track. If you're new to Git,
you can check the [official
tutorial](https://git-scm.com/book/en/v2/Git-Branching-Remote-Branches).

### Passing flags to Git interaction commands

You have to note that there is a special syntax for passing flags to Git
interaction commands. A flag is an argument that starts with either a
single dash `-` or a double dash `--`, e.g. `-f` / `--force` for Git
force push to a remote.

This works for `pyzet status` and `pyzet push`, and also for `pyzet grep`
which is described later. `pyzet pull` and `pyzet remote` don't accept Git
flags.

To pass these flags to a Git executable you have to tell pyzet not to
parse them on its own.

It can be done by adding a special pseudo-argument `--` before passing
any of the flags that should be passed directly to Git (you can find
more details about it in the [argparse
docs](https://docs.python.org/3/library/argparse.html#arguments-containing)).

E.g. to do the mentioned force push with `pyzet push` you have to:

    pyzet push -- -f

Note that there is some freedom regarding the exact placement of `--`
argument.

E.g. to push the `main` branch to `origin`, and add a `--tags` flag, you
can use any of the following:

    pyzet push -- origin main --tags
    pyzet push origin -- main --tags
    pyzet push origin main -- --tags

At the end, the only thing to remember is to include `--` after the pyzet
command (here: `push`), and before the first **Git flag**. So, the
following **won't work**:

    pyzet push origin main --tags # ERROR
    pyzet push origin --tags -- main # ERROR
    pyzet -- push origin main --tags # ERROR

### Git interaction summary

Overall, Git integration is very simple, because pyzet don't want to
complicate Git-related stuff more than it's needed. We think that one
branch is enough, and for more sophisticated Git-related work you can
`cd ~/zet`, and run Git commands directly.

Below, there is also a description of `pyzet grep` command which is the
last one directly interacting with Git.

## Search for anything using grep

Grep is your friend when you try to look for something in your ZK repo.
`pyzet grep` command works by running `git grep` with some handy default
flags.

Unlike `pyzet status|push|pull`, this command offers some
additional options, and you can check them out with `pyzet grep --help`.

You can still pass custom options directly to `git grep` with `--`, as
it was described earlier.

Also, remember that `pyzet grep` will by default look only in files that
are already tracked by Git.

### Simple example

Now, let's try running a grep search in our repo. This example assumes
that both zettels are still there (i.e. the second one wasn't removed).
Let's use `zettel` as a search pattern:

    $ pyzet grep zettel
    20220126232605/README.md
    # This is my first zettel created with pyzet
    The above line is the title of this zettel, and this is part of
    its contents. It's a good practice to wrap lines like that, so zettels

    20220126232716/README.md
    # This is my second zettel

As you can see, we've got four matches in our two files. In your
output, you should also see some nice coloring (e.g. matched pattern
colored with red) if only your terminal configuration supports it.

### Passing multiple patterns

One of nice features of `pyzet grep` is the ability to provide multiple
patterns, one after another. In such case, the output will include only
zettels which contain all of provided patterns in their content.

E.g. by looking for both `zettel` and `part` only one of our zettels
will be listed:

    $ pyzet grep zettel part
    20220126232605/README.md
    # This is my first zettel created with pyzet
    The above line is the title of this zettel, and this is part of
    its contents. It's a good practice to wrap lines like that, so zettels

This will be especially helpful in bigger Zettelkasten repos, where
there are a lot of zettels, and you would like to limit the number of
matches.

However, you have to remember that your patterns need to go one after
another, e.g this will work:

    $ pyzet grep --line-number zettel part
    20220126232605/README.md
    1:# This is my first zettel created with pyzet
    3:The above line is the title of this zettel, and this is part of
    4:its contents. It's a good practice to wrap lines like that, so zettels

And this will also work, but only if you don't pass custom parameters
with `--`:

    $ pyzet grep zettel part --line-number
    20220126232605/README.md
    1:# This is my first zettel created with pyzet
    3:The above line is the title of this zettel, and this is part of
    4:its contents. It's a good practice to wrap lines like that, so zettels

With `--`, argument parser raises an exception:

    $ pyzet grep zettel part --line-number -- --no-color
    pyzet: error: unrecognized arguments: -- --no-color

And this won't work either because grep patterns were split:

    $ pyzet grep zettel --line-number part
    pyzet: error: unrecognized arguments: part

### Grep and `.gitattributes`

You might come into a situation in which `pyzet grep` shows you results
from files that you are not interested in, e.g. SVG graphics which are
not binary and contain a lot of correct English words. It is possible to
filter these results out by telling Git to treat these files like
binary. This can be done by creating a `.gitattributes` file in your ZK
repo. E.g. to filter out SVG, use the following syntax.

    *.svg binary

You can find more information about it in [Git
Docs](https://git-scm.com/docs/gitattributes#_using_macro_attributes).

## Clean command

The last command to go through is `pyzet clean`. It works a bit
similarly to `git clean` but targets a very specific use case: it
removes empty folders at your ZK repo.

Let's try it. At first, let's create an empty folder with `mkdir
~/zet/docs/test`. Now, we can run the command:

    $ pyzet clean
    will delete test
    use '--force' to proceed with deletion

Let's do as asked:

    $ pyzet clean --force
    deleting test

And the folder was removed. If you ever happen to have an empty folder
that matches the timestamp syntax used by pyzet, `pyzet list` output
will show a warning about it. We can simulate it:

Let's remove `README.md` from our only zettel:

    rm ~/zet/docs/20220126232605/README.md

And now, list the zettels:

    $ pyzet list
    WARNING: empty zet folder '20220126232605' detected
    ERROR: there are no zettels at given repo.

Now you can run `pyzet clean --force` to get rid of this warning.

## Downloading images

Zettels are plain Markdown, so you can embed images with the
`![alt](url)` syntax. `pyzet fetch-images` downloads images referenced
with remote `http`/`https` links and replaces those links with paths to
the downloaded files. Thanks to that, images are stored in your ZK repo
and versioned by Git together with the zettel that uses them.

Images are saved next to the zettel, in its own folder, and every zettel
with fetched images is committed with a `FETCH: <title>` message. You
select the zettel in the same way as with `pyzet rm`: without any
arguments it takes the newest zettel, and you can also point to a zettel
with `--id` or keywords (a single match is used without asking). The
`--all` flag processes every zettel in the repo; if a zettel fails, the
error is reported and the rest is still processed, but the command exits
with a non-zero code. Each commit includes only the current zettel and
its downloaded images. If Git rejects a file or the commit fails, the
local edits and downloads remain on disk. Check `git status` before
retrying, as the links may already point to local files.

Let's add an image to the first zettel:

```markdown
# This is my first zettel created with pyzet

Some content.

![diagram](https://example.com/diagram.png)

Tags:

    #tutorial
```

and fetch it:

    $ pyzet fetch-images --id 20220126232605
    [main c27e098] FETCH: This is my first zettel created with pyzet
     2 files changed, 1 insertion(+), 1 deletion(-)
     create mode 100644 docs/20220126232605/diagram.png
    /home/<your-username>/zet/docs/20220126232605/diagram.png was downloaded
    20220126232605 was updated

The zettel now links to `./diagram.png`. Only inline Markdown images are
supported -- reference-style definitions and HTML `<img>` tags are left
alone, and so are images inside code blocks, code spans and HTML
comments. Existing files are never overwritten: a name that is already
taken gets a numeric suffix, e.g. `diagram-1.png`. If any image can't be
downloaded, or the server returns something that isn't an image, the
command stops with an error and the zettel is left untouched.

## Summary

This concludes the tutorial. It should give you a basic idea how to use
pyzet, and create your own ZK repository with it.

If you're new to the Zettelkasten, it might be helpful to read more
about it. We suggest to go through *Inspiration and further reading*
section in the [main
readme](https://github.com/tpwo/pyzet#inspiration-and-further-reading).

If you have any problem, question, or suggestion, feel free to create an
issue on GitHub. We have many ideas how to expand pyzet, so make sure to
go through [opened issues](https://github.com/tpwo/pyzet/issues)
first. **Any feedback is welcome!**
