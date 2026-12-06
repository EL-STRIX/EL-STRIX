<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/svg/dark.svg?v={{ cache_bust }}" />
  <source media="(prefers-color-scheme: light)" srcset="assets/svg/light.svg?v={{ cache_bust }}" />
  <img alt="EL-STRIX Profile Banner" src="assets/svg/dark.svg?v={{ cache_bust }}" width="100%" />
</picture>

<div align="center">

**Contact:** {% if portfolio_url %}[Portfolio ({{ portfolio }})]({{ portfolio_url }}) · {% endif %}{% if linkedin_url %}[LinkedIn]({{ linkedin_url }}) · {% endif %}[GitHub](https://github.com/{{ username }}){% if email %} · [{{ email }}](mailto:{{ email }}){% endif %}

{% set linked_projects = profile_projects | selectattr("url") | list %}

**Featured Repositories:** {% for proj in linked_projects %}[{{ proj.name }}]({{ proj.url }}){% if not loop.last %} · {% endif %}{% endfor %}


</div>

<details>
<summary>Mobile &amp; Plain-Text Profile View</summary>

### {{ name }} (`{{ username }}`)
{% if role %}

{{ role }}
{% endif %}

#### Technical Skills
{% for item in tech_stack %}
- **{{ item.name }}:** {{ item.value }}
{% endfor %}

#### Contact
- **Location:** {{ location }}
- **GitHub:** [{{ username }}](https://github.com/{{ username }})
{% if linkedin_url %}
- **LinkedIn:** [{{ linkedin }}]({{ linkedin_url }})
{% endif %}
{% if portfolio_url %}
- **Portfolio:** [{{ portfolio }}]({{ portfolio_url }})
{% endif %}
{% if email %}
- **Email:** [{{ email }}](mailto:{{ email }})
{% endif %}

#### Featured Projects
{% for proj in profile_projects %}
- {% if proj.url %}[**{{ proj.name }}**]({{ proj.url }}){% else %}**{{ proj.name }}**{% endif %}{% if proj.status %} (`{{ proj.status }}`){% endif %}{% if proj.description %} — {{ proj.description }}{% endif %}{% if proj.stack %} *Stack: {{ proj.stack }}*{% endif %}

{% endfor %}

#### GitHub Statistics
- **Repositories:** {{ total_repos }} (Public: {{ public_repos }}{% if private_repos > 0 %}, Private: {{ private_repos }}{% endif %})
- **Stars Earned:** {{ total_stars }}
- **Commits:** {{ "{:,}".format(total_commits) }} (Contributions: {{ "{:,}".format(total_contributions) }})
- **Pull Requests:** {{ total_prs }} (Merged: {{ merged_prs }})
- **Current Streak:** {{ current_streak }} days (Longest: {{ longest_streak }} days)
- **Followers:** {{ followers }}

</details>

{% include "footer.md" %}
