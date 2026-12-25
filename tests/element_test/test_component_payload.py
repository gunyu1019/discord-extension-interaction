"""What the components send to Discord, and reading it back."""

import discord
import pytest
from discord.ext import interaction


@pytest.mark.parametrize(
    "component, payload",
    [
        (
            interaction.Selection(
                "id",
                options=[interaction.SelectOption(label="A", value="a", default=True)],
                placeholder="Pick",
                max_values=1,
            ),
            {
                "type": 3,
                "custom_id": "id",
                "options": [{"label": "A", "value": "a", "default": True}],
                "placeholder": "Pick",
                "max_values": 1,
            },
        ),
        (
            interaction.ChannelSelection(
                "id", channel_types=[discord.ChannelType.text]
            ),
            {"type": 8, "custom_id": "id", "channel_types": [0]},
        ),
        (
            interaction.RadioGroup(
                "id",
                [
                    interaction.RadioGroupOption("a", "A"),
                    interaction.RadioGroupOption("b", "B", description="Second"),
                ],
            ),
            {
                "type": 21,
                "custom_id": "id",
                "options": [
                    {"value": "a", "label": "A"},
                    {"value": "b", "label": "B", "description": "Second"},
                ],
                "required": True,
            },
        ),
        (
            interaction.CheckboxGroup(
                "id",
                [interaction.CheckboxGroupOption("a", "A")],
                min_values=0,
                required=False,
            ),
            {
                "type": 22,
                "custom_id": "id",
                "options": [{"value": "a", "label": "A"}],
                "min_values": 0,
                "required": False,
            },
        ),
        (
            interaction.Checkbox("id", default=True),
            {"type": 23, "custom_id": "id", "default": True},
        ),
    ],
    ids=lambda x: "" if isinstance(x, dict) else type(x).__name__,
)
def test_payload(component, payload):
    assert component.to_dict() == payload
    assert type(component).from_dict(payload).to_dict() == payload
