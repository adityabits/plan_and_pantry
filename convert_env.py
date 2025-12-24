import yaml
import os

# Read env.yaml
with open('env.yaml', 'r') as f:
    env_data = yaml.safe_load(f)

# Convert to .env format
env_lines = []
for key, value in env_data.items():
    if isinstance(value, str):
        # Quote values with special characters
        if '"' in value or ' ' in value or '$' in value or '\\' in value:
            escaped_value = value.replace('\\', '\\\\').replace('"', '\\"')
            env_lines.append(f'{key}="{escaped_value}"')
        else:
            env_lines.append(f'{key}={value}')
    else:
        env_lines.append(f'{key}={value}')

# Write .env file
with open('.env', 'w') as f:
    f.write('\n'.join(env_lines))
    f.write('\n')

print('✅ Converted env.yaml to .env')