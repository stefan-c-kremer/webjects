# Python widgets and scope rules

Webjects.py programmers build the interface in Python. The framework handles HTML, CSS, JavaScript and browser updates. The examples describe the planned API. See the [runtime guide](README.md) for the subset available in the Bootstrap Image.

## The persistent application

The application is a persistent singleton. The name `application` refers to the existing object in Pyrsisto. Its identity, interface and data survive server restarts.

Classless objects and class instances are both first-class. The application and system objects own their methods directly. The desktop is an instance of Page. Object creation should let a developer choose **Object** without selecting a class, or **Instance of a class** when shared behavior is useful. Inspection, method editing, access control and persistence must work in either case. Only class instances need a class link.

- **Database initialization** creates the minimal application root once. Repeating initialization must preserve the existing root and its contents.
- **Application development** uses ordinary Python statements in a separate administrative session or script to extend the stored object. Developers can add a page, change a property or attach data independently. Replaying the full construction history could overwrite existing objects.
- **Web-server startup** revives the application through the Pyrsisto client. Startup and request handling never run application construction scripts, invoke a singleton constructor or reset stored defaults. If the root is missing, the server should report the initialization problem and leave the database untouched.

### Developer mode on a hosted image

Students, teaching staff and developers enter through the same HTTPS site and login form. One authenticated session identifies the real account. Show **Developer mode** in the site navigation when that account belongs to the image's authorized developer group. Opening the Desktop, Object Inspector or Workspace uses the existing session. Returning to the course keeps that identity. Signing out ends access to both views. No second password, separate browser port or SSH tunnel is required.

Site membership and course enrollment have different scopes. Allow a preauthorized developer to sign in without a course assignment. A course instructor can manage course roles but cannot grant developer membership through the roster. Assigning an instructor role, creating the first course or previewing a developer's account never grants development privileges.

Check the authenticated account's current group membership on the server for every developer request, including direct URLs, reads, edits and execution. Deny access when membership cannot be established. Revocation must stop access from already-open tools. Disable development actions while previewing another user. Keep a separate workspace for each developer and record the real actor for changes. Keep privileged Python execution isolated from the process handling ordinary course requests.

For example, a developer can add a first page in an administrative session.

```python
from webjects import Label, Page, application

application.home = Page()
application.home.title = Label("My Store")
```

Later, the developer can change just the text on the existing label.

```python
from webjects import application

application.home.title.text = "Our Store"
```

The page and label retain their identities. Future sessions see the new default, subject to user overrides. Existing sessions keep their snapshots. Constructors remain useful for creating new children.

## Objects can precede classes

A programmer may build a classless singleton and later discover which behavior to share. A future Inspector should support extracting a class, promoting individual members, moving them back to an instance, assigning or detaching a class, and extracting common behavior into a superclass. Keep instance-specific data on the original object unless the programmer explicitly chooses otherwise.

For example, extracting Person from a contact could promote displayName while leaving each name and address on its own object. Existing references must still reach the same contact. Show affected instances, name conflicts, inherited defaults and changed method approvals before committing. Preserve identity, ownership and permissions, skip constructors and roll back the entire change on failure.

## Programmer's environment

Webjects supplies the minimum interface to open a working copy of the [Bootstrap Image](BOOTSTRAP.md). Subsequent desktop development happens inside the system. Save the resulting Pyrsisto databases as versioned images on GitHub.

Use classes for reusable components. Store primitive Webject class definitions and their implementations in Pyrsisto so the programmer can edit them from the desktop. A unique page can be an ordinary persistent instance with its own children, properties and approved methods. The programmer should be able to develop that instance directly.

### Proposal inspired by Smalltalk-80

Open a development database and resume work on its existing objects. Keep the programmer's workspace separate from the application so each programmer can reopen their own tools without changing the application or its users' views.

1. Select a Webject in a preview. Inspect the interaction instance and show its corresponding application object when one exists. Label the scope explicitly.
2. Open a second inspector on the persistent object. Show its identity, parent, children, properties and methods. Distinguish methods attached to the object from methods supplied by its class.
3. Evaluate selected Python in a separate, trusted development workspace. Allow the result to open in another inspector. Keep execution out of the public web server.
4. After a persistent edit, open a fresh preview session to see the new defaults alongside the original session.

Save workspace text and inspector targets per programmer. Reopening a workspace should resolve those references without replaying any Python statements.

Historical references include the [Xerox environment illustration](https://archive.computerhistory.org/resources/access/text/2024/06/102739398-05-0001-acc.pdf#page=102) and the [Tektronix Smalltalk-80 tutorial on resuming a saved image](https://bitsavers.computerhistory.org/pdf/tektronix/44xx/070-5606-00_4404_Introduction_to_the_Smalltalk-80_System_Aug85.pdf#page=30).

## Building the interface

`Webject` derives from `pyrsisto.Object`. A `Container` is a Webject that owns other Webjects. The Python ownership tree determines visual containment. Assigning a child attaches it directly, and deleting it removes it. Ordinary data attributes do not create visual children.

Two kinds of container keep keys and positions distinct.

- A named container supports both `panel.save` and `panel["save"]` for the same child. Assignment order gives the default display order.
- A list container supports operations such as `rows.append(row)`, `rows[0]` and `del rows[0]`. Indices describe positions.

Either kind can arrange children horizontally, vertically or in a grid. Programmers can build reusable controls by subclassing a container. A shared style supplies defaults, and individual properties override them.

## Layout and sizing

Each container has a `layout` property. Its layout object arranges the container's direct children. Switching from `Horizontal()` to `Vertical()` changes their arrangement without changing their names, order or parent. The same layouts work with named and list containers.

```python
from webjects import Button, FILL, FIT, Horizontal, Panel, TextBox

bar = Panel()
bar.layout = Horizontal(spacing=10, padding=5)
bar.name = TextBox()
bar.name.width = FILL
bar.save = Button("Save")
bar.save.width = FIT
```

The layout reserves 5 units around the contents and 10 between the controls. The button takes the width it needs for its caption and styling. The text box fills the remaining space. The programmer can later adjust `bar.layout.spacing` without rebuilding the controls.

Each Webject has its own `width` and `height`. The following examples use width.

| Expression | Sizing rule |
| --- | --- |
| `width = 200` | Reserve a fixed width of 200 layout units. |
| `width = FIT` | Size to the contents. |
| `width = FILL` | Take available space. |
| `width = Percent(50)` | Take half the parent's available width. |
| `width = Weight(2)` | Take two shares of the remaining width. |

For example, two children with widths `Weight(1)` and `Weight(2)` divide 600 remaining units into 200 and 400. A proposed default is to treat `FILL` as `Weight(1)` when siblings compete for the same space.

### Constructor keywords

Every writable Webject property can be set by keyword at construction, including layout, appearance, sizing, placement and event handlers. A keyword uses the same setter and validation as an assignment. For example, `Button("Save", width=FIT, onclick=self.save)` has the same effect as creating the button and then assigning its `width` and `onclick`. Custom Webjects should preserve this convention for inherited properties and their own writable properties.

### Grid placement

A grid places children automatically in container order, left to right and then down. Set `row` and `column` on a child for explicit placement. Coordinates start at zero. Use `rowspan` and `colspan` to occupy multiple cells. A column count such as `Grid(columns=2)` is enough for a simple form. A list of sizes lets the programmer control individual columns or rows.

```python
from webjects import Button, FILL, FIT, Grid, Label, Panel, TextBox

form = Panel(layout=Grid(columns=[FIT, FILL], spacing=10))
form.title = Label("Customer information", colspan=2)
form.name_label = Label("Name")
form.name = TextBox(width=FILL)
form.save = Button("Save", row=2, column=1)
```

The title spans row 0. The label and text box fill row 1. Save sits on the right in row 2, leaving the lower left cell empty.

**Proposed rule for mixed placement.** Reserve explicitly positioned children first, including all cells they span. Place each remaining child in the first free rectangle that fits, in row order. If two explicit placements overlap, report a layout error identifying both children. This makes an explicit position independent of when the child was attached.

## Appearance and styles

`Style` derives from `pyrsisto.Object`. It participates in persistence and scope snapshots. Assigning a style to a Webject creates a reference to the style without adding a visual child.

```python
from webjects import Button, Color, Font, Panel, Style, application

standard = Style(font=Font("Arial", 14), padding=10)
primary = Style(parent=standard, background=Color.blue, foreground=Color.white)
primary.hover.background = Color.darkblue
primary.pressed.background = Color.navy
primary.disabled.background = Color.grey

# Apply these changes once in an administrative session.
application.theme[Button] = Style(padding=6)
application.actions = Panel()
application.actions.save = Button("Save", style=primary)
application.actions.submit = Button("Submit", style=primary, padding=16)
```

### Resolving a property

Resolve each property independently. The first source that defines it wins.

1. An explicit Webject property, set by assignment or constructor keyword.
2. The Webject's assigned style.
3. The assigned style's parent chain, starting with its immediate parent.
4. The application theme entry for the Webject class in the current snapshot.
5. The containing Webject's resolved value, for inheritable properties only.
6. The framework default.

Font, foreground and text alignment inherit through containment. Background, border, padding, width and height do not. A style's `parent` controls style inheritance independently of visual containment.

In the example, Save gets 10 units of padding from `standard`. Submit gets 16 from its own override. If `standard.padding` changes to 12, Save follows it. After `del application.actions.submit.padding`, Submit also uses 12. A button with no assigned style or padding override gets 6 from the theme.

### Interaction states

Styles can specialize properties for `hover`, `pressed`, `disabled` and `focus`. The browser applies these visual changes locally without requiring a Python callback. The ordering of simultaneous states and their interaction with explicit Webject overrides remain open design questions.

### Shared styles and snapshots

Preserve shared references within each snapshot. Save and Submit should share one copy of `primary` in a session. Editing that copy affects both buttons where they have no override. Editing the application's original style changes defaults for future sessions. Existing sessions keep their own copies, and an interaction already in progress keeps its own rendering.

## Accessing scopes

An **Interaction** is one logical operation, such as handling a click and waiting for confirmation. A **Request** corresponds to one HTTP request. An interaction can span several HTTP requests. The four visual scopes are application, user, session and interaction. HTTP requests do not introduce a fifth visual scope.

For example, a click starts an interaction in HTTP request 1. The response displays a dialog and ends that exchange. HTTP request 2 delivers the answer and resumes the same interaction. A separate click in another tab starts its own interaction, even if the session is shared.

The framework keeps `request` internal. The public `webjects` API exposes no HTTP request object, and handlers receive no HTTP request argument. Application code uses `interaction` for the current visual tree and `event` for the event being handled. Python supplies `self` for bound methods.

Inside a handler, four imported names refer to the roots for the current interaction. Their meaning is independent of where the handler is defined in the tree.

| Name | What it contains | When a change becomes visible |
| --- | --- | --- |
| `application` | Shared defaults | Future sessions unless the user overrides that property |
| `user` | Persistent personal overrides over current application defaults | Future sessions for this user |
| `session` | An independent snapshot of the resolved user tree at session creation | Subsequent interactions in this session |
| `interaction` | An independent snapshot of the session when the interaction begins | Renderings within this interaction |

Only the interaction tree is rendered. A write affects the selected scope alone. For example, changing `application.title.text` leaves established sessions unchanged. A user who customized only `title.foreground` gets the new text and their preferred colour at the next session.

## Moving data between Webjects and application objects

Assignment follows ordinary Python semantics. The right-hand expression is evaluated once. Assigning a string to a text field establishes no ongoing connection to its source. Assigning a mutable object can still share that object, as with shared styles.

```python
from webjects import Button, Panel, TextBox, user


class ProfileEditor(Panel):
    def __init__(self):
        super().__init__()
        self.name = TextBox(value=user.display_name)
        self.save = Button("Save", onclick=self.save_name)
        self.cancel = Button("Cancel", onclick=self.reset_name)

    def save_name(self):
        user.display_name = self.name.value

    def reset_name(self):
        self.name.value = user.display_name
```

This example assumes the editor is created when a user is available. Editing the field leaves the stored name alone. Save explicitly writes the submitted string to the user. Cancel reads the current stored name back into the field, which may differ from the value at the time the editor opened. Neither callback updates the session snapshot.

The framework synchronizes Webjects with the browser. Programmers decide when to read, validate and write application data. There is no automatic data binding or implicit commit.

## Saving a preference

Suppose the page has a settings panel with a colour field and a Save button. The field holds a valid colour. The programmer explicitly chooses all three destinations.

```python
from webjects import Button, interaction, session, user


class SaveButton(Button):
    def onclick(self):
        colour = interaction.settings.colour.value
        user.background = colour
        session.background = colour
        interaction.background = colour
```

Here `self` is `interaction.settings.save`. A second open session keeps its previous background. Omitting the last assignment leaves the current rendering unchanged.

Callback assignment is the usual way to handle events. For example, a settings panel can assign `self.save.onclick = self.save_colour`. In that method, `self` is the panel that owns the bound method. The four scope names still resolve to the same roots.

## Visibility and navigation

Every `Webject` provides `show()` and `hide()`. For ordinary Webjects these are equivalent to setting `visible` to `True` and `False`, respectively. Hiding a container conceals its descendants while preserving each child's own visibility setting. Showing the container again leaves individually hidden children hidden.

An application can own several distinct `Page` objects. Calling `show()` on the destination selects the page to display without changing its parent or writing to the session.

```python
from webjects import Button, Page, TextBox, interaction


class Customers(Page):
    def __init__(self, **properties):
        super().__init__(**properties)
        self.search = TextBox()
        self.settings_button = Button("Settings", onclick=self.open_settings)

    def open_settings(self):
        interaction.settings.show()


class Settings(Page):
    def __init__(self, **properties):
        super().__init__(**properties)
        self.back_button = Button("Customers", onclick=self.open_customers)

    def open_customers(self):
        interaction.customers.show()
```

Attach the pages separately in an administrative session. The server can import the classes without executing these assignments.

```python
from webjects import EAGER, TRANSIENT, application

application.customers = Customers()  # LAZY by default
application.settings = Settings(loading=EAGER)
application.report = Page(loading=TRANSIENT)
```

### Page loading and retention

Each tab displays at most one page at a time. Calling `show()` on another page hides the current page. The outgoing page's loading strategy determines what happens to its browser view.

| Page loading strategy | When the tab loads the view | When the page is hidden |
| --- | --- | --- |
| `EAGER` | At application startup in that tab | Retain the view |
| `LAZY` (default) | On first display in that tab | Retain the view |
| `TRANSIENT` | Each time the page becomes visible | Discard the view and its unsaved input |

Loading a view does not make it active. A retained view preserves unfinished edits and scroll position. For example, a search for Fred remains in Customers while the user visits Settings. A transient report loses unsaved filter edits when hidden. Discarding a view leaves the Python page definition and explicitly saved data intact.

The browser retains the view. Each new interaction starts with a fresh snapshot. Resuming a suspended callback reuses its existing snapshot. A Settings event submits Settings inputs only. When Customers becomes active again, its next event supplies the retained search text. Calling `show()` from a Python callback still requires a server round trip, even when the browser can reuse the destination view.

## Browser input and event handling

Each open page keeps its own unsaved input. Typing into a field changes its value in that page. When an event needs a Python callback, the framework follows these steps.

1. The browser sends the event and the originating page's current input values, including values submitted with earlier events.
2. For a new interaction, the server snapshots the session. A reply to an awaited dialog resumes the existing interaction as described below.
3. The framework checks that the event is allowed and applies submitted values only to recognized, editable inputs in that tree.
4. The framework finds the first matching handler in the interaction tree and follows the propagation rules below. All handlers share the same interaction and can read the current values through ordinary Python attributes.
5. The framework applies display updates and any page switch in the originating tab. The framework releases the interaction when dispatch completes, including any propagation. A handler awaiting a dialog can send a response before it finishes, as described below.

For example, suppose two tabs share a session where `session.name.value` is empty. Both pages have a Greet button whose callback reads `interaction.name.value`.

| Event | Value seen by the callback | Tab A input | Tab B input | Session input |
| --- | --- | --- | --- | --- |
| A types Fred and B types Mary | No callback | Fred | Mary | Empty |
| A clicks Greet | Fred | Fred | Mary | Empty |
| B clicks Greet | Mary | Fred | Mary | Empty |
| A clicks Greet again without typing | Fred | Fred | Mary | Empty |

The last click works because A supplies Fred again. The previous interaction has already been discarded. A greeting written to a label is output, so the browser does not submit it as input on the next event.

## The current event

Import `event` alongside the scope names. During a callback it describes the interaction being handled. The framework passes no event argument, so a bound method takes only `self`. A handler that needs no event information can omit the import.

- `event.sender` is the Webject in the interaction tree that originated the event.
- `event.target` is the Webject on which the current handler was registered or defined.
- `event.type` identifies the event. Other details depend on the interaction, such as `event.key` for a key press.
- `self` retains its usual Python meaning. It refers to the instance on which the method is bound.

Two fields can share a single handler.

```python
from webjects import Label, Panel, TextBox, event


class NamePanel(Panel):
    def __init__(self):
        super().__init__()
        self.first = TextBox()
        self.last = TextBox()
        self.message = Label("")
        self.first.onchange = self.check_name
        self.last.onchange = self.check_name

    def check_name(self):
        field = "First name" if event.sender is self.first else "Last name"
        self.message.text = "" if event.sender.value.strip() else f"{field} is required."
```

When the last name changes, `self` is the panel and `event.sender is self.last` is true. In the earlier `SaveButton.onclick` override, `event.sender is self` is true.

## Event propagation

Start at the sender and walk up its parents until a Webject handles this event type. Run that handler and stop by default. A call to `event.propagate()` asks the framework to resume the search at the current target's parent. Each additional handler must opt in to continue. If no matching handler remains, dispatch ends.

The sender stays fixed while the target changes. In the name panel example, editing the last name gives `event.sender is event.target is self.last`, even though `self` is the panel.

Consider a label inside a customer card inside a page. The label has no click handler. The card and page each define `onclick`.

| Step | Sender | Target | Result |
| --- | --- | --- | --- |
| Click the label | Label | Card | The card handles the click. |
| Card calls `event.propagate()` | Label | Page | The page handles the same click in the same interaction. |

If the card omits the call, the page never receives the click. A button inside the card can likewise handle its own click without activating the card.

I propose that the framework finish the current handler before invoking the next one. Repeated calls within one handler would trigger only one continuation.

## Dialogs

Support both callback assignment and Python coroutines. These examples show alternative handlers for the same action.

```python
from webjects import confirm


def clear_search(self):
    confirm("Clear this search?", onyes=self.clear_field)


def clear_field(self):
    self.search.value = ""


async def clear_search_async(self):
    if await confirm("Clear this search?"):
        self.search.value = ""
```

### Proposed handling of a pending dialog

Keep a private record in the session for each pending dialog, scoped to its originating tab and view. Allocate it when the dialog opens. Store the interaction ID, a dialog ID, expiry and the information needed to route the reply. Keep this bookkeeping outside the visual tree and exclude it from interaction snapshots. Opening a dialog never implicitly saves form edits to session properties.

- **Callback.** Record a reference to a registered action and its receiver's identity. Finish the original handler. On confirmation, resolve the receiver in a fresh interaction and run the action if still valid.
- **Coroutine.** Keep the live task and its pending result in the owning Python worker. Send the dialog to the browser and finish the first HTTP response. A new HTTP request carries the reply. It reaches the owning worker using the session record and completes the pending result. Storing the record alone cannot reconstruct a suspended Python frame after a restart.

Check the replying session, tab, view and dialog ID, and consume each valid reply once. Cancel outstanding waits when they expire or the session ends. If the worker is lost, invalidate the wait and let the user retry.

In this proposal the coroutine retains its original `self`, `interaction` and `event`. The reply supplies the result of `await`. The original HTTP request has ended. The interaction snapshot survives until dispatch completes, is cancelled or expires. Send only changes made after resumption to the still-active view. Recheck any data or permissions the action depends on before committing it, since other events may have run during the wait.

## Implementation requirements

- Resolve imported scope names per interaction. Concurrent interactions must never exchange their active roots.
- Bind `event` for the duration of dispatch and restore the previous context even if a callback raises an exception. Concurrent handlers must see their own events.
- Preserve snapshot isolation for nested Webjects and mutable styles. Bind callbacks to the corresponding instances in the interaction tree when constructing a snapshot.
- Keep user overrides at property granularity. A change to one property must leave unrelated defaults available.

An open question is how to handle a callback that changes a field while the user continues typing in it before the response arrives.

## Academic starter releases

The catalogue pins academic-001 to boot-003. Edit the general desktop in images/boot-003 and keep course additions in forks/academic-001. The release builder assembles a standalone desktop. Treat released sources as immutable. Installed copies have their own state and never track a moving parent.

The catalogue pins academic-002 to boot-004 and reuses the course files from forks/academic-001 through the overlay key. The welcomeHeading entry sets the initial heading on the starter's classless application.welcomePage. For a future fork with changed course features, copy and edit the additions under a new versioned folder and omit the overlay key. Run `python package_release.py --recipient` and test both desktops. If the parent layout no longer has unique insertion points, packaging stops for review. Select the tested version explicitly in the hosted worker and server package before deployment. A new starter does not migrate working copies or the live course database.

## Shared publication of site content

Use classless application objects for new site copy. Define starter fields in the image, override academic wording under forks/academic-003, register allowed fields and limits in webjects/welcome.py and expose an Inspector shortcut with data-content and data-fields. Reuse the component review, publish and restore operations. Render only escaped published text on public pages. Never accept an arbitrary object path from the browser. Include tests for private drafts, access checks, concurrent edits, restoration and the affected public views.
