-- macOS 화면 모드(라이트/다크)를 따라 onenord / onenord-light를 쓴다.
local function apply(mode)
	vim.o.background = mode
	vim.cmd("colorscheme onenord")
	if vim.fn.exists("*lightline#init") == 1 then
		vim.fn["lightline#init"]()
		vim.fn["lightline#colorscheme"]()
		vim.fn["lightline#update"]()
	end
end

return {
	{
		"rmehri01/onenord.nvim",
		priority = 1000,
		config = function()
			require("onenord").setup({})
			apply(vim.o.background == "light" and "light" or "dark")
		end,
	},
	{
		"f-person/auto-dark-mode.nvim",
		opts = {
			update_interval = 2000,
			set_dark_mode = function() apply("dark") end,
			set_light_mode = function() apply("light") end,
		},
	},
	{
		"kyazdani42/nvim-web-devicons",
		opts = {},
	},
	{
		"itchyny/lightline.vim",
		config = function()
			vim.opt.laststatus = 2
			vim.opt.showmode = false

			-- lightline의 one 테마는 background(light/dark)를 따라 색을 바꾼다.
			vim.g.lightline = {
				colorscheme = "one",
			}
		end,
	},
}
