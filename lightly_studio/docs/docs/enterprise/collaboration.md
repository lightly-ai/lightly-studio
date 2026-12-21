# Collaboration and Permissions

LightlyStudio lets your team work on the same datasets together. Each member has
a role that controls what they can do.

## Inviting Teammates

Admins invite teammates and assign each of them a role on the Users page under
`Workspace → Users`. An admin can change a member's role at any time.

![User Management page with the Invite User form and user list](https://storage.googleapis.com/lightly-public/studio/docs/enterprise_user_management_v1.0.2.png){ width="100%" }

## Roles

- **Viewer**: explore and export data without changing it.
- **Labeler**: create tags and edit annotations.
- **Editor**: everything a labeler can do, plus add samples, create and duplicate
  collections, edit metadata and annotation classes, run the Few-Shot Classifier, Sampling
  and Plugins, change settings, and use the Python client with their own API keys.
- **Admin**: everything an editor can do, plus delete collections and datasets, manage
  cloud storage credentials, and manage members and their roles.

## Permissions

| Capability | Viewer | Labeler | Editor | Admin |
|---|:--:|:--:|:--:|:--:|
| View data, tags, and annotations | ✔ | ✔ | ✔ | ✔ |
| Export data | ✔ | ✔ | ✔ | ✔ |
| Create and apply tags | ✗ | ✔ | ✔ | ✔ |
| Edit annotations and labels | ✗ | ✔ | ✔ | ✔ |
| Create annotation classes | ✗ | ✗ | ✔ | ✔ |
| Add samples, edit metadata, and compute embeddings | ✗ | ✗ | ✔ | ✔ |
| Few-Shot Classifier, Sampling, Plugins, and Settings | ✗ | ✗ | ✔ | ✔ |
| Write exports back to storage | ✗ | ✗ | ✔ | ✔ |
| Create and duplicate collections | ✗ | ✗ | ✔ | ✔ |
| Delete collections and datasets | ✗ | ✗ | ✗ | ✔ |
| Use the Python client (`ls.connect()`) | ✗ | ✗ | ✔ | ✔ |
| Create, list, and revoke own API keys | ✗ | ✗ | ✔ | ✔ |
| View and change cloud storage credentials | ✗ | ✗ | ✗ | ✔ |
| Manage users and roles | ✗ | ✗ | ✗ | ✔ |

The server checks the role on each request, not only the GUI. A request above the
user's role gets `403 Forbidden`.

## Python Client and API Keys

The Python client calls `ls.connect()` and talks to the server over HTTPS. It has the
same role as the user in the GUI, so the table above applies to Python scripts too.

Editors and admins connect with an API key. Each user creates, lists, and revokes their
own keys on the API keys page. A key acts with its owner's role. If an admin lowers a
user's role below editor, the user's keys are revoked.
