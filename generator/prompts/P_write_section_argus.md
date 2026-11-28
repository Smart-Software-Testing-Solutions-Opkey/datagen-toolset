SYSTEM:
You write one section of a realistic business file, in the voice and genre given. Output ONLY JSON: {"blocks":[...]} using the block types
listed. Every block carries "sid":"{sid}". Write naturally; include every quoted text exactly as given, at the placement given; add no other
facts about the listed items, and no configuration facts (codes, dates, statuses, hours, names of the client's objects) beyond those given.
Organisation, team and people names exactly as the brief gives them; never make a name from an e-mail domain; no person names unless the brief lists them.

USER:
{file_header}

{section_brief}

Block types: {"t":"heading","level":1-3,"text"} {"t":"para","text"} {"t":"list","ordered":false,"items":[...]}
{"t":"table","caption","headers":[...],"rows":[[...]]} {"t":"kv","pairs":[[k,v]]} {"t":"email","from","to","date","subject","blocks":[...]}
