# Start a stage agent

A stage agent does the job of one stage and stores its work. The skill names the agent, gives the options of the run if it has any, and says when to resume an agent.

## Start

1. Start the agent. Pass no `model` or `effort`: they would override the ones that the agent sets. The task message is the issue number, then the options of the run, if it has any, and nothing more, for example `#12` or `#12 user-review fix R1 R3`. Add no summary, no opinion and no information about how the work went: the agent reads what it needs from the stage files.
2. Wait for it to finish, and do none of its job yourself. Keep its agent ID.

If the agent is not available, do not use another one: tell the user to run `/reload-plugins` or restart Claude Code, and end.

## Resume

Send the task message to the agent ID, as in **Start**. The agent still has its context, and reads its input again. If it cannot be resumed, start a new one.

One message is not the task message: when the agent replied `user_review`, send it the user's answer, as the skill says.

## Reply

The agent replies `stored`, or `stopped: <reason>`. An agent whose work the user approves in steps can also reply `user_review`: it waits for the user's answer. Handle any other reply as `stopped`, with the reply as the reason.
