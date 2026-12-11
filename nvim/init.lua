-- Set leader key BEFORE loading lazy.nvim
vim.g.mapleader = " "

-- Setup lazy.nvim
require("config.lazy")

-- OSC 52 clipboard (works over SSH/Zellij/tmux via terminal)
vim.g.clipboard = {
	name = "OSC 52",
	copy = {
		["+"] = require("vim.ui.clipboard.osc52").copy("+"),
		["*"] = require("vim.ui.clipboard.osc52").copy("*"),
	},
	paste = {
		["+"] = require("vim.ui.clipboard.osc52").paste("+"),
		["*"] = require("vim.ui.clipboard.osc52").paste("*"),
	},
}

-- General settings
vim.cmd("set encoding=utf-8")
vim.cmd("set title")
vim.opt.number = true
vim.opt.numberwidth = 3
vim.opt.wildmenu = true
vim.opt.wildmode = "full"
vim.opt.scrolloff = 5
vim.opt.lazyredraw = true
vim.opt.hidden = true
vim.opt.hlsearch = true
vim.opt.incsearch = true
vim.opt.showmatch = true
vim.opt.showcmd = true
vim.opt.autoindent = true
vim.opt.smartindent = true
vim.opt.shiftwidth = 2
vim.opt.tabstop = 2
vim.opt.expandtab = true
vim.opt.signcolumn = "yes" -- for vim-gitgutter

-- mdr: 마크다운 리더 (cmygray/mdr). 파일이 바뀌면 앱이 스스로 다시 그립니다.
-- mdr 명령(CLI)이 PATH에 있으면 그것으로 열고(원격·SSH 팬이면 링크를 냄),
-- 없으면 번들 식별자로 이 Mac의 mdr.app을 바로 엽니다.
vim.api.nvim_create_user_command("Mdr", function()
	local file = vim.fn.expand("%:p")
	if file == "" then
		return vim.notify("mdr: 파일에 연결된 버퍼가 아닙니다", vim.log.levels.WARN)
	end
	local cmd = vim.fn.executable("mdr") == 1 and { "mdr", file } or { "open", "-b", "kim.two.mdr", file }
	vim.fn.jobstart(cmd, { detach = true })
end, {})

-- Keymaps
vim.keymap.set("v", "//", 'y/<C-R>"<CR>N')
local to_abc = vim.fn.stdpath("config") .. "/tools/to-abc"
local function leave_insert_and_switch_to_abc()
	if vim.fn.executable(to_abc) == 1 then
		vim.fn.jobstart({ to_abc }, { detach = true })
	end
	return "<Esc>"
end
vim.keymap.set("i", "<C-c>", leave_insert_and_switch_to_abc, { expr = true })
-- 한글 입력 상태에서는 Ctrl+c가 <C-ㅊ>로 들어온다
vim.keymap.set("i", "<C-ㅊ>", leave_insert_and_switch_to_abc, { expr = true })
vim.keymap.set("n", "Y", "y$")

vim.keymap.set("", ",,", ":e $MYVIMRC<cr>")
vim.keymap.set("", ",,,", ":source $MYVIMRC<cr>")

-- Movement in insert mode
vim.keymap.set("i", "<C-h>", "<C-o>h")
vim.keymap.set("i", "<C-l>", "<C-o>a")
vim.keymap.set("i", "<C-j>", "<C-o>j")
vim.keymap.set("i", "<C-k>", "<C-o>k")

-- Copy to clipboard
vim.keymap.set("v", "<C-c>", '"+y')

-- Buffers
vim.keymap.set("n", "<C-w>d", ":bp<CR>:bd#<CR>", { silent = true })
vim.keymap.set("n", "<C-w>D", ":%bd\\|e#<CR>", { silent = true })
vim.keymap.set("n", "<PageUp>", ":bprevious!<CR>", { silent = true })
vim.keymap.set("n", "<PageDown>", ":bnext!<CR>", { silent = true })

vim.keymap.set("n", "<leader>zz", ":!zed %:p<CR>")

-- GitHub commit navigation
local function open_commit_in_github()
	local commit_hash = vim.fn.expand("<cword>")
	local repo_url = vim.fn.system("gh browse -n"):gsub("\n+$", "")
	local commit_url = repo_url .. "/commit/" .. commit_hash

	vim.fn.system("open " .. commit_url)
end

vim.keymap.set("n", "<leader>cc", open_commit_in_github, { desc = "Open commit in GitHub" })

-- Auto-equalize windows on terminal resize
vim.api.nvim_create_autocmd("VimResized", {
	pattern = "*",
	callback = function()
		vim.cmd("wincmd =")
	end,
	desc = "Auto-equalize window sizes when terminal is resized",
})

-- Command aliases
vim.cmd([[
  command W w
  command Wq wq
  command WQ wq
  command Wqa wqa
  command WQA wqa
  command WQa wqa

  command Q q
  command Qa qa
  command QA qa

  command Bd bd
  command BD bd

  command TN tabnew
  command TC tabclose

  command! -nargs=0 P :let @+ = expand('%:p')
]])

-- :PP command - copy selected code with file path to clipboard
vim.api.nvim_create_user_command("PP", function(opts)
	local file_path = vim.fn.expand("%:p")
	local start_line = opts.line1
	local end_line = opts.line2
	local lines = vim.api.nvim_buf_get_lines(0, start_line - 1, end_line, false)
	local code = table.concat(lines, "\n")
	local result = file_path .. ":" .. start_line .. "-" .. end_line .. "\n" .. code
	vim.fn.setreg("+", result)
	vim.notify("Copied to clipboard: " .. file_path .. ":" .. start_line .. "-" .. end_line, vim.log.levels.INFO)
end, { range = true, desc = "Copy selected code with file path to clipboard" })

-- :QMD command - open current markdown buffer in QuickMD.app
vim.api.nvim_create_user_command("QMD", function()
	local file_path = vim.fn.expand("%:p")
	if file_path == "" then
		vim.notify("QMD: buffer has no file name", vim.log.levels.ERROR)
		return
	end
	if vim.fn.fnamemodify(file_path, ":e"):lower() ~= "md" then
		vim.notify("QMD: not a .md file: " .. vim.fn.fnamemodify(file_path, ":t"), vim.log.levels.ERROR)
		return
	end
	if vim.fn.filereadable(file_path) == 0 then
		vim.notify("QMD: file not saved to disk yet: " .. file_path, vim.log.levels.ERROR)
		return
	end
	if vim.bo.modified then
		vim.notify("QMD: buffer has unsaved changes; QuickMD shows the file on disk", vim.log.levels.WARN)
	end
	vim.system({ "open", "-a", "QuickMD", file_path }, { text = true }, function(res)
		if res.code ~= 0 then
			vim.schedule(function()
				vim.notify("QMD: failed to open QuickMD: " .. vim.trim(res.stderr or ""), vim.log.levels.ERROR)
			end)
		end
	end)
end, { desc = "Open current .md buffer in QuickMD" })

-- Load module configurations only when plugins are available
vim.api.nvim_create_autocmd("User", {
	pattern = "LazyDone",
	callback = function()
		-- Only load modules after lazy.nvim has loaded all plugins
		local modules_path = vim.fn.stdpath("config") .. "/modules"
		local modules = vim.fn.globpath(modules_path, "*.vim", false, true)

		for _, module in ipairs(modules) do
			-- Skip loading modules that might conflict with lazy.nvim
			local module_name = vim.fn.fnamemodify(module, ":t:r")
			if
				not vim.tbl_contains({
					"autopairs",
					"avante",
					"conform",
					"diffview",
					"git-conflict",
					"kulala",
					"oil",
					"render-markdown",
					"telescope",
					"treesitter",
					"ufo",
				}, module_name)
			then
				vim.cmd("source " .. module)
			end
		end
	end,
})
