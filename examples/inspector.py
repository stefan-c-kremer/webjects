# Run once in the Workspace with Trust method edits enabled.
desktop.inspector = Panel("Inspector")
panel = desktop.inspector
panel.name = TextArea("Name")
panel.inspect = Button("Inspect")
panel.result = TextArea("Attributes", readonly=True)
panel.inspect.onclick = Method('''
def onclick(self):
    from webjects import children, interaction
    panel = interaction.inspector
    child = dict(children(interaction)).get(panel.name.value)
    panel.result.value = "Missing" if child is None else str(dir(child))
''')
